"""Live village state for the platform and the demo.

One pump cluster (P1) on the real held-out demo day from reports/proof.json. The day is planned in
30-minute slots by Surya Planner on the P10/P50/P90 forecast. A simulated clock drives the edge
controller, which runs the pump, the mill and the battery charger on the day's real sun through the
in-process Altivar drive model. Every half hour the sun just measured is compared with the forecast. When it is off by
more than a third (sinchai_planner.nowcast, the rule of the yearly comparison) the rest of the day is planned again,
the change is explained, and Saathi calls the farmers it touches. The plan never sees the sun that is still to come.

Who gets the sun: only a field that can be finished is promised water (promise_live.py). A time promised to a farmer
moves only when the weather changes, never for another booking. A held time that is still unpaid half an hour before it
starts goes to the next farmer or the mill.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import math
import threading
from collections import deque
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np
from sinchai_devices.adapter import InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.changeover import Changeover, SimContactors
from sinchai_devices.charger import SimCharger
from sinchai_devices.flow_meter import SimFlowMeter
from sinchai_devices.physics import default_pump
from sinchai_edge.controller import EdgeController, EdgePlan, EdgeSlot, MemoryUplink
from sinchai_edge.signing import sign_plan
from sinchai_jal.budget import WaterBudget, season_of
from sinchai_planner import nowcast
from sinchai_planner.optimizer import Loads, Plan, PlanInput, Request, Scenario, solve
from sinchai_planner.replan import cause_of, explain_diff, say, why_gone
from sinchai_schemas import constants as C

from . import db, morning, resume
from .promise_live import DAY_H, NO_PLACE, answer, day_name, days_left, in_kattha, m3_per_kattha, outlook
from .settings import ROOT, settings

STARTED = datetime.now(UTC).isoformat(timespec="seconds")  # a page that sees another one knows that its private village is gone
SLOT_MIN = 30
DAY_START_H = 6
N_SLOTS = 24  # 06:00 - 18:00
OPERATOR_SLOTS = [k for k in range(N_SLOTS) if 7 * 60 <= DAY_START_H * 60 + k * SLOT_MIN < 17 * 60]  # somebody is at the pump
PIECE_M3 = 10.0  # carrying the pipe to another field and back takes 20 minutes; at full flow that is ten cubic metres
NOTICE_MIN = 20  # a farmer who is moved forward needs this long to reach the field; the machines use the sun until then
KEEP_REPORTS = 200  # the latest readings and events of the box that stay in memory; the events are in the receipts and the log
RUNS_FOR_S = 60  # a machine that was reset must run this long before anybody is told that it runs
STOOD_STILL = ("the pump stood still", "पंप रुका हुआ था")  # why a time changed, in English and Hindi


def load_proof() -> dict:
    for name in ("proof.json", "proof_quick.json"):
        p = ROOT / "reports" / name
        if p.exists():
            return json.loads(p.read_text())
    raise FileNotFoundError("reports/proof.json missing: run `make proof`")


def _minutes(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:5]) if hhmm else 0


def half_hour_series(hourly: list[float]) -> np.ndarray:
    """Hourly means labelled at HH:30 -> 30-minute slots 06:00-18:00 by interpolation at slot centres."""
    hours = np.array([6.5 + i + 0.5 for i in range(len(hourly))])  # centre of each labelled hour
    centres = np.array([DAY_START_H + (k + 0.5) * SLOT_MIN / 60 for k in range(N_SLOTS)])
    return np.clip(np.interp(centres, hours, hourly, left=0.0, right=0.0), 0, None)


def sun_arrays(d: dict) -> tuple[np.ndarray, ...]:
    """What came, and the dim, middle and bright forecast, in half hours."""
    return tuple(half_hour_series(d[k]) for k in ("pv_actual_kw", "pv_q10_kw", "pv_q50_kw", "pv_q90_kw"))


def as_request(s: db.Session, b: db.Booking, day: str) -> list[Request]:
    """An open booking as the planner sees it; nothing when it is full.

    When cloud leaves too little sun, a field that is half watered is finished first, then the fields in the order of the
    days they were told, then water that is paid for, then water that is only held."""
    left = max(b.m3_requested - b.m3_delivered, 0.0)
    if left <= 0.05:
        return []
    p, f = s.get(db.Plot, b.plot_id), s.get(db.Farmer, b.farmer_id)
    told = min(x for x in (b.finish_by, p.need_by if p else None, "9999") if x)  # the day we told counts, not only the crop's
    wait = days_left(told, day) if told != "9999" else 0
    prio = 1.0 + (0.5 if p and p.stage == "mid" else 0.0) + (1.0 if b.paid else 0.0) + max(3.0 - 1.5 * wait, 0.0) + \
        (4.0 if b.paid and b.m3_delivered > 0.05 else 0.0)
    # A time that is held but not paid is never moved forward: the farmer has until half an hour before it to pay.
    held = None
    if not b.paid and b.slot_start:
        first = (int(b.slot_start[:2]) - DAY_START_H) * 60 + int(b.slot_start[3:5])
        held = list(range(first // SLOT_MIN, N_SLOTS))
    return [Request(b.id, b.farmer_id, left, prio, allowed_slots=held, due_today=b.paid and wait == 0, tenant=bool(f and f.tenant))]


@dataclass
class Event:
    ts: str
    kind: str
    data: dict


class Subscriber:
    """One open screen. Every plan, receipt and call is kept in order; of telemetry only the latest reading is kept,
    because a jump of eight hours makes 1,400 of them and they must not push out the events that matter."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.wake = asyncio.Event()
        self.events: deque[Event] = deque(maxlen=2000)
        self.telemetry: Event | None = None

    def push(self, ev: Event) -> None:
        if ev.kind == "telemetry":
            self.telemetry = ev
        else:
            self.events.append(ev)
        with contextlib.suppress(RuntimeError):  # the loop closed: the screen is gone
            self.loop.call_soon_threadsafe(self.wake.set)  # events come from worker threads

    def drain(self) -> list[Event]:
        self.wake.clear()
        out = []
        while self.events:
            out.append(self.events.popleft())
        tel, self.telemetry = self.telemetry, None
        return out + ([tel] if tel else [])


class EventBus:
    def __init__(self) -> None:
        self.log: deque[Event] = deque(maxlen=2000)  # everything but telemetry
        self.telemetry: deque[Event] = deque(maxlen=400)
        self.subscribers: list[Subscriber] = []
        self.lock = threading.Lock()

    def take_over(self, st: VillageState) -> None:
        """Serve the state that replaces this one after a reset, so open screens keep receiving events."""
        with self.lock:
            self.log, self.telemetry = st.bus.log, st.bus.telemetry
        st.bus = self

    def publish(self, ts: str, kind: str, data: dict) -> None:
        ev = Event(ts, kind, data)
        with self.lock:
            (self.telemetry if kind == "telemetry" else self.log).append(ev)
            subs = list(self.subscribers)
        for x in subs:
            x.push(ev)


@dataclass
class VillageState:
    day: str
    pv_actual: np.ndarray
    q10: np.ndarray
    q50: np.ndarray
    q90: np.ndarray
    clock: datetime
    pump_id: str = "P1"
    plan: Plan | None = None
    plan_input: PlanInput | None = None
    scenarios: list[Scenario] = field(default_factory=list)
    plan_version: int = 0
    diffs: list[dict] = field(default_factory=list)
    cloud_at: str | None = None  # when the measured sun first fell out of the forecast
    nowcasts: int = 0
    recent_days_m3: list[float] = field(default_factory=list)  # what the sun of the last seven days could have pumped
    no_place: list[str] = field(default_factory=list)  # fields told no; called in this order when a place becomes free
    bus: EventBus = field(default_factory=EventBus)
    budget: WaterBudget = field(default_factory=lambda: WaterBudget.for_cluster())
    model: AltivarModel | None = None
    edge: EdgeController | None = None
    uplink: MemoryUplink = field(default_factory=MemoryUplink)
    callbacks: list[dict] = field(default_factory=list)
    lock: threading.RLock = field(default_factory=threading.RLock)
    mill_backlog_kg: float = 120.0
    chaff_hours: float = 2.0
    battery_kwh: float = 6.0
    offers: dict = field(default_factory=dict)
    released: set[str] = field(default_factory=set)  # unpaid bookings that lost their held time
    helper_at_machine: bool = True  # somebody simulated stands at the mill and the cutter and presses the ready button
    stood_since: datetime | None = None  # the machine stands still: a fault, a dry well, or a person said stop
    machine_note: dict | None = None  # why the machine waits although nothing is wrong with it, for the operator: {what, until}
    waiting: list[str] = field(default_factory=list)  # bookings whose farmers were told so
    told: dict[str, dict] = field(default_factory=dict)  # booking -> the change its farmer heard about last
    times: dict[str, list[dict]] = field(default_factory=dict)  # booking -> every time its farmer was told, the first one first
    reset_at: datetime | None = None  # the drive was reset and has not yet shown that it runs
    dark_until: dict[str, int] = field(default_factory=dict)  # machine -> first slot it is planned again after too little sun
    before_restart: list[str] = field(default_factory=list)  # what the plan said when the server stopped
    evening_of: str = ""  # the last day whose sundown calls were made
    _replan_for: str = ""
    _slot_seen: int = -1
    neighbours: dict = field(default_factory=dict)  # pump id -> cluster.Neighbour
    joined: dict[str, str] = field(default_factory=dict)  # visitor's phone -> the farmer it plays
    autoplay: bool = False
    speed: float = 60.0
    _display_scen: list = field(default_factory=list)

    def __post_init__(self) -> None:
        self.expected = {"P10": self.q10.copy(), "P50": self.q50.copy(), "P90": self.q90.copy()}

    @property
    def cloud_applied(self) -> bool:
        return self.cloud_at is not None

    # ---------------- time ----------------
    def slot_index(self, t: datetime | None = None) -> int:
        t = t or self.clock
        return int(((t.hour - DAY_START_H) * 60 + t.minute) // SLOT_MIN)

    def slot_label(self, k: int) -> str:
        m = DAY_START_H * 60 + k * SLOT_MIN
        return f"{m // 60:02d}:{m % 60:02d}"

    def pv_now(self, t: datetime | None = None) -> float:
        t = t or self.clock
        x = (t.hour + t.minute / 60 + t.second / 3600 - DAY_START_H) * 60 / SLOT_MIN - 0.5
        return float(np.interp(x, np.arange(N_SLOTS), self.pv_actual, left=0.0, right=0.0))

    # ---------------- planning ----------------
    def _requests(self, s: db.Session) -> list[Request]:
        out = []
        for b in s.query(db.Booking).filter(db.Booking.day == self.day, db.Booking.pump_id == self.pump_id,
                                            db.Booking.status.in_(db.OPEN)).all():
            if b.paid or b.id not in self.released:
                out += as_request(s, b, self.day)
        return out

    def scenarios_now(self) -> list[Scenario]:
        """The forecast of the morning, scaled by what the measured sun has shown since."""
        return [Scenario(n, p, self.expected[n].copy()) for n, p in (("P10", 0.3), ("P50", 0.4), ("P90", 0.3))]

    def _watch_the_sky(self, k: int) -> None:
        """Half hour `k` begins: did the one that just ended give the sun that was expected of it?"""
        seen = k - 1
        if not 1 <= seen < N_SLOTS - 1 or self.nowcasts >= nowcast.MOST_A_DAY:
            return
        measured, forecast = float(self.pv_actual[seen]), float(self.expected["P50"][seen])
        if not nowcast.left_forecast(measured, forecast):
            return
        r = nowcast.ratio(measured, forecast)
        most = C.get("pv_kwp")
        self.expected = {n: nowcast.scaled(x, seen, r, SLOT_MIN / 60, most) for n, x in self.expected.items()}
        self.nowcasts += 1
        now = self.clock.strftime("%H:%M")
        if r < 1 and self.cloud_at is None:
            self.cloud_at = now
        self.bus.publish(self.clock.isoformat(), "nowcast", {
            "message": f"The last half hour gave {measured:.1f} kW of sun where {forecast:.1f} was expected",
            "measured_kw": round(measured, 2), "expected_kw": round(forecast, 2), "cloud": r < 1})
        # Cloud may move a farmer's time. More sun than expected never does: it goes to whoever is next.
        res = self.solve_plan(reason=f"{'cloud' if r < 1 else 'more sun'} at {now}", freeze_from_now=True,
                              cause="weather" if r < 1 else "sun")
        if self.stood_since is None:  # while the machine stands still nobody is told a time; they are called when it runs
            self._callbacks_for(res["changes"])

    def build_input(self, s, freeze_from_now: bool = False, extra: list[Request] | None = None,
                    hold: bool = True, water_first: bool = False, closer: bool = False, on_the_phone: str = "") -> PlanInput:
        """Plan input from the bookings and the current forecast. Past slots get zero sun in the copy the
        solver sees; the display and the plan-diff explainer keep the real forecast (self.scenarios).

        `hold` keeps every time already promised to a farmer: a new booking only gets sun that is still free. Only a
        change in the weather re-plans without it. `water_first`: even the machine that is due now makes room, because
        the pump stood still and a farmer is owed water. `closer`: sun became free before a promised time, so everybody may
        start earlier, and nobody ends later than promised. Nobody is called to the field with less than NOTICE_MIN to walk
        there, except whoever books or pays at this moment (`on_the_phone`)."""
        self._sync_meter(s)
        reqs = self._requests(s) + list(extra or [])
        scen = self.scenarios_now()
        solver_scen = [Scenario(x.name, x.prob, x.pv_kw.copy()) for x in scen]
        frozen: dict[int, str] = {}
        now_k = max(self.slot_index(), 0)
        ids = {r.id for r in reqs}
        known = [sp.action for sp in self.plan.slots] if self.plan is not None else self.before_restart
        if freeze_from_now:
            for t in range(min(now_k, N_SLOTS)):
                frozen[t] = "idle"
                for sc in solver_scen:
                    sc.pv_kw[t] = 0.0
            # Freeze the running slot and the next one (60 min) so nobody is moved at the last moment. A slot whose
            # farmer cancelled or did not pay is free again, and so is the next slot if nothing was planned in it.
            for t in range(now_k, min(now_k + 60 // SLOT_MIN, N_SLOTS) if known else now_k):
                a = known[t]
                if water_first and not a.startswith("req:"):
                    continue
                if not (a.startswith("req:") and a[4:] not in ids or a == "idle" and t > now_k or t < self.dark_until.get(a, 0)):
                    frozen[t] = a
        if closer and known:
            for r in reqs:
                if mine := [t for t in range(now_k, N_SLOTS) if known[t] == f"req:{r.id}"]:
                    r.allowed_slots = [t for t in r.allowed_slots or range(now_k, N_SLOTS) if t <= mine[-1]]
        elif hold and known:
            for t in range(now_k, N_SLOTS):
                if known[t].startswith("req:") and known[t][4:] in ids:
                    frozen[t] = known[t]
        if freeze_from_now and known and (closer or not water_first):
            has_water = self.edge.active.booking_id if self.edge and self.edge.active else None
            soon = [t for t in range(now_k, N_SLOTS) if (DAY_START_H * 60 + t * SLOT_MIN) - (self.clock.hour * 60 + self.clock.minute) < NOTICE_MIN]
            for r in reqs:
                if r.id not in (has_water, on_the_phone, *(x.id for x in extra or [])):
                    r.allowed_slots = [t for t in (range(N_SLOTS) if r.allowed_slots is None else r.allowed_slots) if t not in soon or known[t] == f"req:{r.id}"]
        self._display_scen = scen
        return PlanInput(
            slot_starts=[f"{self.day}T{self.slot_label(k)}" for k in range(N_SLOTS)], slot_h=SLOT_MIN / 60,
            scenarios=solver_scen, requests=reqs,
            loads=Loads(mill_backlog_kg=self.load_left_kwh("mill") / C.get("mill_kwh_per_kg"),
                        mill_kwh_per_kg=C.get("mill_kwh_per_kg"),
                        mill_max_kw=C.get("mill_rated_kw"),
                        mill_value_rs_per_kwh=C.get("mill_rs_per_kg") / C.get("mill_kwh_per_kg"),
                        chaff_hours=self.load_left_kwh("chaff") / C.get("chaff_cutter_kw"), chaff_kw=C.get("chaff_cutter_kw"),
                        chaff_value_rs_per_kwh=C.get("chaff_cutter_rs_per_hour") / C.get("chaff_cutter_kw"),
                        battery_kwh_demand=self.load_left_kwh("battery"),
                        battery_value_rs_per_kwh=0.1,  # packs take the sun that no machine can use, and never a machine's turn
                        wait_until=dict(self.dark_until)),
            budget_remaining_m3=self.budget.remaining(datetime.fromisoformat(self.day).date()),
            operator_slots=OPERATOR_SLOTS, frozen=frozen or None, time_limit_s=8.0, water_early=1.0, piece_m3=PIECE_M3,
            changeover_rs=20.0, expected_times=True,
        )

    def load_day_kwh(self) -> dict[str, float]:
        """The most each machine can use today: grain waiting at the mill, fodder to cut, packs to charge."""
        return {"mill": self.mill_backlog_kg * C.get("mill_kwh_per_kg"),
                "chaff": self.chaff_hours * C.get("chaff_cutter_kw"), "battery": self.battery_kwh}

    def load_left_kwh(self, load: str) -> float:
        done = self.edge.load_kwh(load, self.day) if self.edge else 0.0
        left = self.load_day_kwh()[load] - done
        return left if left > 0.02 else 0.0

    def _sync_meter(self, s) -> None:
        """Water already pumped for the booking that is running now, so a re-plan only plans what is left."""
        if self.edge is None or self.edge.active is None or self.edge.active.booking_id is None:
            return
        b = s.get(db.Booking, self.edge.active.booking_id)
        if b is not None:
            b.m3_delivered = round(self.edge.delivered_m3.get(b.id, 0.0), 3)
            s.commit()

    def water_left(self, s: Any, pump_id: str) -> float:
        """What the groundwater limit leaves one pump this season. Every pump has its own, fed by its own receipts."""
        mine = self.budget if pump_id == self.pump_id else water_budget(s, pump_id, self.day)
        return mine.remaining(date.fromisoformat(self.day))

    def solve_plan(self, reason: str = "initial", freeze_from_now: bool = False, cause: str = "bookings", on_the_phone: str = "") -> dict:
        """Plan again. Times already promised stay where they are unless cloud came. `cause`: bookings, free (a field was
        full early), weather (cloud), sun (more than expected, or too little to turn a machine) or standstill."""
        now = cause == "free" and on_the_phone != ""  # somebody pays while a machine has the pump: water goes first
        with self.lock, db.session() as s:
            inp = self.build_input(s, freeze_from_now, hold=cause != "weather", water_first=cause == "standstill" or now, closer=cause == "free",
                                   on_the_phone=on_the_phone)
        plan = solve(inp)
        if cause == "weather" and (held := self._half_hour_more(plan)):
            inp.frozen = {**(inp.frozen or {}), **held}
            plan = solve(inp)
        return self.adopt(plan, inp, reason, self._display_scen, cause)

    def _half_hour_more(self, new: Plan) -> dict[int, str]:
        """Slots to hold for the field that has water while the cloud comes: half an hour more than the dim forecast needs.
        Without it the water ran past the time told in 45 of 143 cases of 2022 and 2023, with it in 25 (reports/cloud_margin.json).
        The machines give the half hour, never another farmer, and a field that is full early frees it at once. A time already
        told is kept while it is long enough."""
        k = self.slot_index()
        if self.plan is None or not 0 <= k < N_SLOTS or not (field := new.slots[k].action).startswith("req:"):
            return {}
        end, told = (max((x.slot for x in p.slots if x.slot > k and x.action == field), default=k) for p in (new, self.plan))
        until = min(end + 1 if end > told else told, OPERATOR_SLOTS[-1])
        others = [x.slot for x in new.slots if k < x.slot <= until and x.action.startswith("req:") and x.action != field]
        until = min([until, *(t - 1 for t in others)])
        return {t: field for t in range(k, until + 1)} if until > end else {}

    def adopt(self, plan: Plan, inp: PlanInput, reason: str, display_scen: list[Scenario], cause: str = "bookings") -> dict:
        """Make `plan` the current plan: keep past slots as they ran, write slot times to bookings,
        explain the change, push it to the edge and publish it."""
        weather = cause == "weather"
        with self.lock, db.session() as s:
            now_k = self.slot_index()
            old_plan, old_scen = self.plan, self.scenarios
            if old_plan is not None:
                for t in range(min(now_k, N_SLOTS)):
                    plan.slots[t] = old_plan.slots[t]
            self.plan, self.plan_input, self.scenarios = plan, inp, display_scen
            self.plan_version += 1
            booking_slots: dict[str, list[int]] = {}
            for sp in plan.slots:
                if sp.action.startswith("req:"):
                    booking_slots.setdefault(sp.action[4:], []).append(sp.slot)
            for b in s.query(db.Booking).filter(db.Booking.day == self.day, db.Booking.pump_id == self.pump_id).all():
                ks = booking_slots.get(b.id)
                if ks:
                    b.slot_start = self.slot_label(min(ks))
                    b.slot_end = self.slot_label(max(ks) + 1)
                    if b.id not in self.times and b.status in db.OPEN:
                        self.times[b.id] = [{"at": self.clock.strftime("%H:%M"), "kind": "booked", "start": b.slot_start, "end": b.slot_end}]
                elif b.status in ("confirmed", "paid") and b.m3_delivered < b.m3_requested - 0.05:
                    b.slot_start = b.slot_end = None
            s.commit()
            changes = []
            bookings = {b.id: b for b in s.query(db.Booking).filter(db.Booking.day == self.day, db.Booking.pump_id == self.pump_id)}
            names = {bid: (f.display_name if (f := s.get(db.Farmer, b.farmer_id)) else bid) for bid, b in bookings.items()}
            for bid, name in names.items():  # people read names, not booking numbers
                reason = reason.replace(bid, name)
            if old_plan is not None:
                changes = [c.__dict__ for c in explain_diff(old_plan, plan, old_scen, display_scen, names)]
                because = STOOD_STILL if cause == "standstill" else cause_of(old_plan, old_scen, display_scen, SLOT_MIN)
                # Slots that already ran cannot have moved; drop artefacts from the frozen past.
                cutoff = self.slot_label(now_k)

                def future_m3(pl: Plan, action: str) -> float:
                    return sum(sp.water_m3.get("P50", 0.0) for sp in pl.slots
                               if sp.action == action and self.slot_label(sp.slot) >= cutoff)

                kept = []
                for c in changes:
                    c["cause"] = cause
                    if c["subject"] == "battery":  # it fills up on what is left, whenever that is
                        continue
                    c["old_slots"] = [x for x in c["old_slots"] if x >= cutoff]
                    c["new_slots"] = [x for x in c["new_slots"] if x >= cutoff]
                    if c["old_slots"] == c["new_slots"]:
                        continue
                    b, done = bookings.get(c["subject"]), False
                    if c["kind"] in ("moved", "added", "dropped"):
                        act = f"req:{c['subject']}"
                        c["old_m3"] = round(future_m3(old_plan, act), 1)
                        c["new_m3"] = round(future_m3(plan, act), 1)
                        c["kind"] = "moved" if c["old_slots"] and c["new_slots"] else "added" if c["new_slots"] else "dropped"
                        done = b is not None and b.m3_delivered >= b.m3_requested - 0.3
                    c["reason_en"], c["reason_hi"] = say(c["kind"], c["subject"], names.get(c["subject"], c["subject"]), c["old_slots"],
                                                         c["new_slots"], cause=because, done=done, why_not=why_gone(plan, c["old_slots"], cause in ("weather", "sun")),
                                                         step=SLOT_MIN)
                    kept.append(c)
                if weather:
                    kept += self._less_water(old_plan, plan, future_m3, {c["subject"] for c in kept}, names, because)
                ahead = outlook(self, s, self.pump_id) if kept else {}
                for c in kept:
                    if (b := bookings.get(c["subject"])) is not None:
                        c.update(self._in_words(s, b, c.get("new_m3", 0.0), ahead))
                s.commit()
                changes = kept
                self.diffs.append({"version": self.plan_version, "at": self.clock.strftime("%H:%M"), "reason": reason,
                                   "changes": changes})
            self._push_edge_plan()
            summary = self.plan_summary()
            self.bus.publish(self.clock.isoformat(), "plan", {"version": self.plan_version, "reason": reason,
                                                              "changes": changes, "summary": summary})
            resume.save(self)
            return {"version": self.plan_version, "status": plan.status, "solve_s": round(plan.solve_s, 3),
                    "mip_gap": plan.mip_gap, "changes": changes, "summary": summary}

    def _in_words(self, s, b: db.Booking, today_m3: float, ahead: dict[str, int | None]) -> dict:
        """What the farmer hears about a booking: how much of the field gets water today, how much later, and by which day."""
        p = s.get(db.Plot, b.plot_id)
        left = max(b.m3_requested - b.m3_delivered, 0.0)
        today = min(today_m3, left)
        rest = left - today if left - today > 2 else 0.0
        today_k, rest_k = in_kattha(m3_per_kattha(p, b.m3_requested), b.m3_delivered + today, rest)
        out = {"rest_m3": round(left - today, 1), "today_kattha": today_k, "rest_kattha": rest_k}
        if rest:
            days = ahead.get(b.id)
            out["at_risk"] = days is None
            b.finish_by = out["finish_by"] = day_name(max(days_left(p.need_by, self.day) if days is None else days, 1), self.day)
        return out

    def _less_water(self, old: Plan, new: Plan, future_m3: Any, already: set[str], names: dict[str, str],
                    because: tuple[str, str]) -> list[dict]:
        """Farmers who keep their time but will get clearly less water in it. They must hear it from us first."""
        out = []
        for action in sorted({sp.action for sp in new.slots[self.slot_index():] if sp.action.startswith("req:")}):
            before, after = future_m3(old, action), future_m3(new, action)
            if action[4:] in already or before - after < 3:
                continue
            ks = [self.slot_label(sp.slot) for sp in new.slots if sp.action == action and sp.slot >= self.slot_index()]
            hh = next(sp.household for sp in new.slots if sp.action == action)
            en, hi = say("less", action[4:], names.get(action[4:], action[4:]), ks, ks, cause=because, m3=(before, after), step=SLOT_MIN)
            out.append({"kind": "less", "subject": action[4:], "household": hh, "old_slots": ks, "new_slots": ks,
                        "old_m3": round(before, 1), "new_m3": round(after, 1), "cause": "weather", "reason_en": en, "reason_hi": hi})
        return out

    def plan_summary(self) -> dict:
        p = self.plan
        if p is None:
            return {}
        return {
            "water_m3_p50": round(p.total("water", "P50"), 1), "water_m3_p10": round(p.total("water", "P10"), 1),
            "mill_kwh_p50": round(p.total("mill", "P50"), 2), "chaff_kwh_p50": round(p.total("chaff", "P50"), 2),
            "battery_kwh_p50": round(p.total("battery", "P50"), 2),
            "pv_kwh_p50": round(float(np.sum(self.scenarios[1].pv_kw)) * SLOT_MIN / 60, 2),
        }

    def _push_edge_plan(self) -> None:
        if self.edge is None or self.plan is None:
            return
        with db.session() as s:
            paid = {b.id: b.paid for b in s.query(db.Booking).filter(db.Booking.day == self.day).all()}
            m3 = {b.id: b.m3_requested for b in s.query(db.Booking).filter(db.Booking.day == self.day).all()}
        slots = []
        for sp in self.plan.slots:
            start = f"{self.day}T{self.slot_label(sp.slot)}"
            end = f"{self.day}T{self.slot_label(sp.slot + 1)}"
            if sp.action.startswith("req:"):
                bid = sp.action[4:]
                slots.append(EdgeSlot(start, end, "water", bid, m3.get(bid, 0.0), paid.get(bid, False)))
            else:
                slots.append(EdgeSlot(start, end, sp.action if sp.action != "idle" else "idle"))
        left = self.budget.remaining(datetime.fromisoformat(self.day).date())
        ep = EdgePlan(self.pump_id, self.plan_version, slots, left, self.load_day_kwh()).to_json()
        self.edge.receive_plan(sign_plan(settings().edge_secret.encode(), ep))

    # ---------------- simulation ----------------
    def advance(self, minutes: float, step_s: float = 20.0) -> None:
        """Advance the simulated clock, stepping the edge controller and drive."""
        end = self.clock + timedelta(minutes=minutes)
        while self.clock < end:
            dt = 1.0 if self.edge is not None and self.edge.switching else step_s  # a changeover is watched closely
            self.clock = min(self.clock + timedelta(seconds=dt), end)
            self._step()

    def _step(self) -> None:
        if self.edge is None:
            return
        with self.lock:
            if self.slot_index() != self._slot_seen:
                self._slot_seen = self.slot_index()
                self._release_unpaid(self._slot_seen)
                self._watch_the_sky(self._slot_seen)
                if self.stood_since is not None:
                    self._tell_it_stopped()
                if self._slot_seen >= N_SLOTS:
                    self._at_controller(self.edge.finish_day)
                    called = self._owed_tomorrow()
                    if self.evening_of != self.day:
                        self.evening_of = self.day
                        morning.evening(self, called)
                resume.save(self)
            self._at_controller(self.edge.step)
            if self.helper_at_machine and self.edge.waiting_ready:
                self._at_controller(lambda now: self.edge.press_ready(now, by="simulated helper"))
            if self.reset_at is not None:
                self._look_if_it_runs()
            t = self.edge.drive.read_telemetry()
            self.bus.publish(self.clock.isoformat(), "telemetry", {
                **t.model_dump(), "pv_kw": round(self.pv_now(), 3), **(self.model.ui_extras() if self.model else {}),
                "active_booking": self.edge.active.booking_id if self.edge.active else None})

    def _at_controller(self, act: Any) -> None:
        """Do one thing at the controller and deal with everything it reports back."""
        with self.lock:
            n_before = len(self.edge.events)
            act(self.clock)
            for ev in self.edge.events[n_before:]:
                if ev["kind"] == "event":
                    self._on_edge_event(ev)
            del self.edge.events[:-KEEP_REPORTS]  # a reading a minute, for each visitor's village: over days that filled the server
            self.uplink.sent.clear()
            if self._replan_for:
                why, self._replan_for = self._replan_for, ""
                self.solve_plan(reason=why, freeze_from_now=True, cause="sun")

    # ---------------- a machine that stands still ----------------
    def stop_machine(self) -> None:
        """A person at the pump says stop. It holds until start_again()."""
        self._at_controller(self.edge.stop)

    def start_again(self) -> None:
        """The cause is fixed and everybody is clear: reset the drive and plan what is left of the day."""
        self._at_controller(self.edge.acknowledge)
        if not self.autoplay:  # a day that is not playing moves on by the minute in which the motor is watched
            for _ in range(4):
                if self.reset_at is not None:
                    self.advance(0.5)

    def _tell_it_stopped(self) -> None:
        """Phone the farmer whose time it is. Only once, and not when their water is already in the field."""
        k = self.slot_index()
        if self.plan is None or not 0 <= k < N_SLOTS or not self.plan.slots[k].action.startswith("req:"):
            return
        bid = self.plan.slots[k].action[4:]
        with db.session() as s:
            b = s.get(db.Booking, bid)
        if bid in self.waiting or b is None or not b.paid or b.m3_delivered >= b.m3_requested - 0.3:
            return
        self.waiting.append(bid)
        self._call(b.farmer_id, "callback_stopped", {"kind": "stopped", "subject": bid})

    def _was_reset(self) -> None:
        """Plan what is left of the day. Whoever lost their time gets the next free sun, before the mill."""
        self.reset_at = self.clock
        since = self.stood_since
        self._after_stop: list[dict] = []
        if since is not None and self.clock > since and self.slot_index() < N_SLOTS:
            res = self.solve_plan(reason=f"stood still {since:%H:%M} to {self.clock:%H:%M}", freeze_from_now=True, cause="standstill")
            self._after_stop = res["changes"]

    def _look_if_it_runs(self) -> None:
        """"It runs again" is said only after a minute without a new fault, and with the motor turning if one should be."""
        if (self.clock - self.reset_at).total_seconds() < RUNS_FOR_S:
            return
        t = self.edge.drive.read_telemetry()
        if t.fault not in (None, "NOF") or (self.edge.active is not None and self.edge.active.kind != "idle" and t.freq_hz <= 0):
            return
        self.reset_at = None
        self._runs_again()

    def _runs_again(self) -> None:
        since, self.stood_since = self.stood_since, None
        waiting, self.waiting = self.waiting, []
        if since is None or self.slot_index() >= N_SLOTS:
            return
        self._callbacks_for([c for c in self._after_stop if c.get("subject") not in waiting])
        for bid in waiting:
            self._tell_new_time(bid)

    def _tell_new_time(self, bid: str) -> None:
        from .agents.saathi import spoken_range

        mine = [sp for sp in self.plan.slots[self.slot_index():] if sp.action == f"req:{bid}"]
        with db.session() as s:
            b = s.get(db.Booking, bid)
            words = self._in_words(s, b, sum(sp.water_m3.get("P50", 0.0) for sp in mine), outlook(self, s, self.pump_id))
            s.commit()
        change = {"kind": "again" if mine else "tomorrow", "subject": bid, **words}
        rest = {"rest": words["rest_kattha"], "day": words.get("finish_by")}
        if not mine:
            self._call(b.farmer_id, "callback_again_tomorrow", change, **rest)
            return
        slots = [self.slot_label(sp.slot) for sp in mine]
        self._call(b.farmer_id, "callback_again_partial" if words["rest_kattha"] else "callback_again", change,
                   new=lambda lang: spoken_range(slots, lang, self.clock.strftime("%H:%M")), today=words["today_kattha"], **rest)

    def _owed_tomorrow(self) -> list[str]:
        """The day ended while the machine stood still."""
        waiting, self.waiting = self.waiting, []
        for bid in waiting:
            with db.session() as s:
                b = s.get(db.Booking, bid)
                words = self._in_words(s, b, 0.0, outlook(self, s, self.pump_id))
                s.commit()
            self._call(b.farmer_id, "callback_again_tomorrow", {"kind": "tomorrow", "subject": bid, **words},
                       rest=words["rest_kattha"], day=words.get("finish_by"))
        return waiting

    def _release_unpaid(self, k: int) -> None:
        """A held time that is not paid half an hour before it starts goes to the next farmer or the mill."""
        if self.plan is None or not 0 <= k < N_SLOTS:
            return
        ahead = max(int(C.get("unpaid_release_min")) // SLOT_MIN, 1)
        soon = {sp.action[4:] for sp in self.plan.slots[k:k + ahead + 1] if sp.action.startswith("req:")}
        gone = []
        with db.session() as s:
            for bid in sorted(soon - self.released):
                b = s.get(db.Booking, bid)
                if b is not None and not b.paid:
                    gone.append((bid, b.farmer_id, b.slot_start))
        if not gone:
            return
        for bid, fid, start in gone:
            self.released.add(bid)
            self.bus.publish(self.clock.isoformat(), "released", {"booking_id": bid, "farmer_id": fid, "slot_start": start})
            self._call(fid, "callback_released", {"kind": "released", "subject": bid}, old=start or "-")
        res = self.solve_plan(reason=f"{', '.join(g[0] for g in gone)} not paid in time", freeze_from_now=True)
        self._callbacks_for([c for c in res["changes"] if c.get("subject") not in {g[0] for g in gone}])
        self.place_free()

    def place_free(self) -> None:
        """Sun became free: call the farmers who were told no, first the first, if their field can be finished now."""
        for pid in list(self.no_place):
            with db.session() as s:
                p = s.get(db.Plot, pid)
                if p is None:
                    self.no_place.remove(pid)
                    continue
                ans = answer(self, s, p, p.need_m3)
            if ans.yes:  # one call at a time: this farmer has the first right to the place
                self.offer_place(pid, ans.days)
                return

    def offer_place(self, plot_id: str, days: int) -> None:
        """Call a farmer who was told no: the field can be full in so many days after all."""
        self.no_place.remove(plot_id)
        with db.session() as s:
            p = s.get(db.Plot, plot_id)
            db.Refusal.settle(s, plot_id, "called back")
            s.commit()
        self._call(p.farmer_id, "callback_place", {"kind": "place", "subject": plot_id},
                   kattha=in_kattha(m3_per_kattha(p, p.need_m3), p.need_m3)[0], day=day_name(days, self.day))

    def paid(self, booking_id: str) -> None:
        """Payment arrived: a booking that had lost its held time gets the next free sun."""
        with db.session() as s:
            b = s.get(db.Booking, booking_id)
            waiting = b is not None and b.day == self.day and b.pump_id == self.pump_id and (
                booking_id in self.released or b.slot_start is None)
        self.released.discard(booking_id)
        if waiting:
            self.solve_plan(reason=f"{booking_id} paid", freeze_from_now=self.slot_index() > 0, on_the_phone=booking_id)
        elif b is not None and b.day == self.day and b.pump_id == self.pump_id and self._free_now(booking_id):
            res = self.solve_plan(reason=f"{booking_id} paid", freeze_from_now=True, cause="free", on_the_phone=booking_id)
            self._callbacks_for(res["changes"])
        else:
            self._push_edge_plan()

    def _free_now(self, booking_id: str) -> bool:
        """No field has water at this moment, and this one waits for a later hour: whoever just paid can start at once."""
        k = self.slot_index()
        if self.plan is None or self.stood_since is not None or not OPERATOR_SLOTS[0] <= k <= OPERATOR_SLOTS[-1]:
            return False
        ahead = [sp.action for sp in self.plan.slots[k:]]
        return not ahead[0].startswith("req:") and f"req:{booking_id}" in ahead and not (self.edge and self.edge.active and self.edge.active.booking_id)

    def _on_edge_event(self, ev: dict) -> None:
        from .ledger_service import record_load_receipt, record_water_receipt

        typ = ev.get("type")
        self.bus.publish(self.clock.isoformat(), "edge", ev)
        if typ in ("stopped", "drive_fault", "dry_run_cutoff", "changeover_failed", "drive_not_set_up"):  # nothing runs before a reset
            self.reset_at = None
            if self.stood_since is None:
                self.stood_since = self.clock
                self._tell_it_stopped()
            resume.save(self)
        if typ in ("pump_low_sun", "stop_not_seen", "controller_idle", "controller_runs_on"):
            self.machine_note = {"what": typ, "until": ev["until"][11:16] if ev.get("until") else None}
        elif typ in ("slot_started", "stop_seen", "acknowledged", "stopped"):
            self.machine_note = None
        if typ == "acknowledged":
            self._was_reset()
            resume.save(self)
        if typ in ("mill_low_sun", "chaff_low_sun") and self.slot_index() < N_SLOTS:
            # Too little sun to turn it now, and probably for the next hour. A machine that needs less may run instead.
            load = typ.split("_")[0]
            self.dark_until[load] = self.slot_index() + 1 + 60 // SLOT_MIN
            name = {"mill": "flour mill", "chaff": "chaff cutter"}[load]
            self._replan_for = f"too little sun for the {name}"
        if typ == "load_completed":
            with db.session() as s:
                r = record_load_receipt(s, self.pump_id, ev["load"], ev["kwh"], datetime.fromisoformat(ev["start"]),
                                        datetime.fromisoformat(ev["ts"]))
                if r is not None:
                    self.bus.publish(self.clock.isoformat(), "receipt", r)
        if typ == "slot_completed" and ev.get("m3", 0) > 0:
            with db.session() as s:
                b = s.get(db.Booking, ev["booking_id"])
                if b is None:
                    return
                b.m3_delivered = ev["m3"]
                done = b.m3_delivered >= b.m3_requested - 0.3
                if done:
                    b.status = "completed"
                s.commit()
                r = record_water_receipt(s, b, ev["m3"], ev.get("kwh", 0.0), datetime.fromisoformat(ev["start"]),
                                         datetime.fromisoformat(ev["ts"]), by_meter=ev.get("method") == "meter",
                                         total_drive_m3=ev.get("drive_m3"))
                if r is not None:
                    self.budget.record(datetime.fromisoformat(self.day).date(), r["m3"])
                    self.bus.publish(self.clock.isoformat(), "receipt", r)
            resume.save(self)
            if done and self.plan is not None and any(
                    sp.action == f"req:{ev['booking_id']}" for sp in self.plan.slots[self.slot_index():]):
                # Finished ahead of plan: the rest of the held time is free for the next farmer or the mill.
                res = self.solve_plan(reason=f"{ev['booking_id']} finished early", freeze_from_now=True, cause="free")
                self._callbacks_for([c for c in res["changes"] if c.get("subject") != ev["booking_id"]])

    def _callbacks_for(self, changes: list[dict]) -> None:
        from .agents.saathi import callback_message

        with db.session() as s:
            for c in changes:
                if c["kind"] not in ("moved", "dropped", "added", "less") or not c.get("household") or not self._worth_a_call(c):
                    continue
                f = s.get(db.Farmer, c["household"])
                if f is None:
                    continue
                self.told[c["subject"]] = c
                self._ring(f, callback_message(f, c, self.clock.strftime("%H:%M"), self.day), c)

    def _worth_a_call(self, c: dict) -> bool:
        """A farmer is not phoned twice for the same news: only when less or more of the field gets water, when the time
        starts at another hour, or when water that runs already will take an hour longer or shorter."""
        last = self.told.get(c["subject"])
        if last is None or c["kind"] == "dropped" or c.get("at_risk"):
            return True
        if (c.get("today_kattha"), c.get("rest_kattha")) != (last.get("today_kattha"), last.get("rest_kattha")):
            return True
        now = self.clock.strftime("%H:%M")
        (a0, a1), (b0, b1) = ((x["new_slots"][0], x["new_slots"][-1]) if x.get("new_slots") else ("", "") for x in (last, c))
        started = a0 <= now and b0 <= now
        return (not started and a0 != b0) or abs(_minutes(a1) - _minutes(b1)) >= 60

    def _call(self, farmer_id: str, key: str, change: dict, **kw: Any) -> None:
        """Phone a farmer with one of the standard messages. A value that depends on the language is given as a function."""
        from .agents import i18n

        with db.session() as s:
            f = s.get(db.Farmer, farmer_id)
        if f is None:
            return
        kw = {k: v(f.language) if callable(v) else v for k, v in kw.items()}
        if kw.get("day"):
            kw["day"] = i18n.day_word(kw["day"], self.day, f.language)
        if kw.get("old"):
            kw["old"] = i18n.clock(kw["old"], f.language)
        self._ring(f, i18n.say(key, f.language, name=i18n.person(f.display_name.split()[0], f.language), **kw), change)

    def answer_of(self, farmer_id: str, ask: dict, other: dict | None) -> None:
        """What the owner of the other pump said, told to the farmer; after a no also who else could come (`other`)."""
        from .agents import i18n

        def pump(x: dict) -> dict:
            days = math.ceil(x["hours"] / DAY_H)
            return {"hours": lambda lang: i18n.hours(x["hours"], days, lang), "price": x["price_rs"]}

        def owner(name: str):
            return lambda lang: i18n.person(name, lang)

        key = "callback_pump_yes" if ask["free"] else "callback_pump_no" if other else "callback_pump_none"
        kw = pump(ask) if ask["free"] else {"next": owner(other["name"]), **pump(other)} if other else {}
        self._call(farmer_id, key, {"kind": "other_pump", "free": ask["free"]}, seller=owner(ask["seller"]), **kw)

    def time_ahead(self, bid: str) -> dict | None:
        """The hours this booking still has today, from now on; the ones that already ran are not in it."""
        now = max(self.slot_index(), 0)
        ks = [sp.slot for sp in self.plan.slots[now:] if sp.action == f"req:{bid}"] if self.plan else []
        return {"start": max(self.slot_label(ks[0]), self.clock.strftime("%H:%M")), "end": self.slot_label(ks[-1] + 1)} if ks else None

    def _ring(self, f: db.Farmer, text: str, change: dict) -> None:
        if (bid := change.get("subject")) and change["kind"] != "place":
            self.times.setdefault(bid, []).append({"at": self.clock.strftime("%H:%M"), "kind": change["kind"],
                                                   **(change.get("hours") or self.time_ahead(bid) or {"start": None, "end": None})})
        cb = {"at": self.clock.strftime("%H:%M"), "farmer_id": f.id, "name": f.display_name,
              "language": f.language, "channel": "ivr_callback", "text": str(text), "text_en": getattr(text, "en", None),
              "change": change}
        self.callbacks.append(cb)
        self.bus.publish(self.clock.isoformat(), "callback", cb)

    def _told_no(self, s: Any, farmers: dict[str, db.Farmer]) -> list[dict]:
        """Who heard a no today: first those who still wait, in the order in which place_free rings them, then what became of the
        others. `outcome` is the one of db.Refusal."""
        last = {r.plot_id: r for r in s.query(db.Refusal).filter(db.Refusal.day == self.day).order_by(db.Refusal.id)}
        ids = [*self.no_place, *(i for i in last if i not in self.no_place)]
        return [{"plot_id": x.id, "farmer_id": x.farmer_id, "farmer": farmers[x.farmer_id].display_name, "pump_id": x.pump_id, "crop": x.crop, "need_m3": x.need_m3,
                 "kattha": in_kattha(m3_per_kattha(x, x.need_m3), x.need_m3)[0], "need_by": x.need_by, "waits": i in self.no_place,
                 "at": last[i].at if i in last else None, "outcome": last[i].outcome if i in last else "no water yet"}
                for i in ids if (x := s.get(db.Plot, i)) is not None]

    def snapshot(self) -> dict[str, Any]:
        p = self.plan
        with db.session() as s:
            bookings = {b.id: b for b in s.query(db.Booking).filter(db.Booking.day == self.day).all()}
            farmers = {f.id: f for f in s.query(db.Farmer).all()}
            told_no = self._told_no(s, farmers)
        slots = []
        if p:
            for sp in p.slots:
                bid = sp.action[4:] if sp.action.startswith("req:") else None
                b = bookings.get(bid) if bid else None
                f = farmers.get(b.farmer_id) if b else None
                slots.append({"slot": sp.slot, "start": self.slot_label(sp.slot), "action": sp.action.split(":")[0],
                              "booking_id": bid, "farmer": f.display_name if f else None,
                              "tenant": f.tenant if f else None,
                              "water_m3": {k: round(v, 2) for k, v in sp.water_m3.items()},
                              "mill_kwh": round(sp.mill_kwh["P50"], 2), "chaff_kwh": round(sp.chaff_kwh["P50"], 2),
                              "battery_kwh": round(sp.battery_kwh["P50"], 2)})
        return {
            "day": self.day, "day_no": morning.days().index(self.day) + 1 if self.day in morning.days() else 1, "of_days": len(morning.days()),
            "next_day": morning.day_after(self.day), "server_since": STARTED, "clock": self.clock.strftime("%H:%M"), "plan_version": self.plan_version,
            "cloud_applied": self.cloud_applied, "cloud_at": self.cloud_at, "slots": slots, "told_no": told_no,
            "forecast": {"labels": [self.slot_label(k) for k in range(N_SLOTS)],
                         "q10": self.q10.round(3).tolist(), "q50": self.q50.round(3).tolist(),
                         "q90": self.q90.round(3).tolist(), "actual": self.pv_actual.round(3).tolist(),
                         "nowcast": [round(float(s.pv_kw[k]), 3) for s in self.scenarios[1:2] for k in range(N_SLOTS)]
                         if self.scenarios else []},
            "summary": self.plan_summary(), "diffs": self.diffs[-5:], "callbacks": self.callbacks[-10:],
            "budget": {"annual_m3": round(self.budget.annual_m3, 0),
                       "remaining_m3": round(self.budget.remaining(datetime.fromisoformat(self.day).date()), 0),
                       "used_m3": {k: round(v, 1) for k, v in self.budget.used_m3.items()}},
            "edge": self.edge.status() if self.edge else None, "playing": self.autoplay,
        }


_STATE: VillageState | None = None  # the base village; visitors' villages live in villages.py
_INITIAL: dict[str, Any] = {}  # the morning plans of the seeded day, solved once and copied into new villages


def get_state() -> VillageState:
    global _STATE
    code = db.VILLAGE.get()
    if code is not None:
        from . import villages

        st = villages.get(code).state
        assert st is not None
        return st
    if _STATE is None:
        _STATE = build_state()
    return _STATE


def reset_state(going_on: Any = None, day: str | None = None) -> VillageState:
    """Build the base village's day again (its database is restored by the caller). `going_on` sets a day that had
    already begun back to where it was, before the first plan is made; `day` is that day when it is not the first."""
    global _STATE
    old = _STATE
    _STATE = build_state(going_on=going_on, day=day)
    if old is not None:
        old.bus.take_over(_STATE)
    return _STATE


def remember_morning() -> None:
    """Keep the base village's first plans so that opening a private village does not solve them again."""
    from . import cluster

    st = get_state()
    _INITIAL.update(plan=deepcopy(st.plan), input=st.plan_input, scenarios=st.scenarios,
                    neighbours={k: deepcopy(n.plan) for k, n in cluster.neighbours().items()})


def water_budget(s: Any, pump_id: str, day: str, before: str | None = None) -> WaterBudget:
    """The groundwater limit of one pump, with what its receipts of the last twelve months say it has drawn. `before`: only
    receipts that began earlier than this."""
    since = (date.fromisoformat(day) - timedelta(days=365)).isoformat()
    b = WaterBudget.for_cluster()
    for r in s.query(db.LedgerRow).filter(db.LedgerRow.kind == "water", db.LedgerRow.pump_id == pump_id, db.LedgerRow.start >= since):
        if before is None or r.start < before:
            b.used_m3[season_of(date.fromisoformat(r.start[:10]))] += r.m3
    return b


def build_state(from_initial: bool = False, going_on: Any = None, day: str | None = None) -> VillageState:
    day = day or morning.first_day()
    d = morning.sun_of(day)
    actual, q10, q50, q90 = sun_arrays(d)
    st = VillageState(day=day, recent_days_m3=list(d.get("recent_days_m3", [])), pv_actual=actual, q10=q10, q50=q50, q90=q90,
                      clock=datetime.fromisoformat(f"{day}T06:00"))
    st.model = AltivarModel(pump=default_pump(), pv_kw=lambda now: st.pv_now(),
                            clock=lambda: (st.clock - datetime.fromisoformat(f"{day}T00:00")).total_seconds())
    drive = InProcessAltivar(st.model)
    st.edge = EdgeController(st.pump_id, drive, settings().edge_secret.encode(), st.uplink, stop_seen=True,
                             output=Changeover(drive, SimContactors()), flow_meter=SimFlowMeter(lambda: st.model.water_m3),
                             charger=SimCharger(spare_kw=lambda: st.pv_now() - st.model.power_kw, clock=st.model.clock))
    with db.session() as s:
        if (told := s.get(db.Memory, ("H00", NO_PLACE))) is not None:
            st.no_place = list(told.value)
        st.budget = water_budget(s, st.pump_id, day, before=day)
    if from_initial and _INITIAL:
        from .cluster import Neighbour

        st.adopt(deepcopy(_INITIAL["plan"]), _INITIAL["input"], "initial", _INITIAL["scenarios"])
        st.neighbours = {k: Neighbour(k, deepcopy(p), 1, [sp.action for sp in p.slots]) for k, p in _INITIAL["neighbours"].items()}
    else:
        if going_on is not None:
            going_on(st)
        st.solve_plan("initial", freeze_from_now=st.slot_index() > 0)
    return st
