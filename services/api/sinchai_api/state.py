"""Live village state for the platform and the demo.

One pump cluster (P1) on the real held-out demo day from reports/proof.json. The day is planned in
30-minute slots by Surya Planner on the P10/P50/P90 forecast. A simulated clock drives the edge
controller, which runs the pump, the mill and the battery charger on the day's real sun through the
in-process Altivar drive model. At 13:40 the nowcast replaces the afternoon forecast with what the sky is
actually doing; the planner re-flows, explains the change, and Saathi calls the farmers whose slots moved.

Who gets the sun: a time promised to a farmer moves only when the weather changes, never for another
booking. A held time that is still unpaid half an hour before it starts goes to the next farmer or the mill.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
import time
from collections import deque
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import numpy as np
from sinchai_devices.adapter import InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.changeover import Changeover, SimContactors
from sinchai_devices.charger import SimCharger
from sinchai_devices.physics import default_pump
from sinchai_edge.controller import EdgeController, EdgePlan, EdgeSlot, MemoryUplink
from sinchai_jal.budget import WaterBudget
from sinchai_planner.optimizer import Loads, Plan, PlanInput, Request, Scenario, solve
from sinchai_planner.replan import cause_of, explain_diff, say
from sinchai_schemas import constants as C

from . import db
from .settings import ROOT, settings

SLOT_MIN = 30
DAY_START_H = 6
N_SLOTS = 24  # 06:00 - 18:00
CLOUD_AT = "13:40"
STOOD_STILL = ("the pump stood still", "पंप रुका हुआ था")  # why a time changed, in English and Hindi


def load_proof() -> dict:
    for name in ("proof.json", "proof_quick.json"):
        p = ROOT / "reports" / name
        if p.exists():
            return json.loads(p.read_text())
    raise FileNotFoundError("reports/proof.json missing: run `make proof`")


def half_hour_series(hourly: list[float]) -> np.ndarray:
    """Hourly means labelled at HH:30 -> 30-minute slots 06:00-18:00 by interpolation at slot centres."""
    hours = np.array([6.5 + i + 0.5 for i in range(len(hourly))])  # centre of each labelled hour
    centres = np.array([DAY_START_H + (k + 0.5) * SLOT_MIN / 60 for k in range(N_SLOTS)])
    return np.clip(np.interp(centres, hours, hourly, left=0.0, right=0.0), 0, None)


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
    cloud_applied: bool = False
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
    stood_since: datetime | None = None  # the machine stands still: a fault, a dry well, or a person said stop
    waiting: list[str] = field(default_factory=list)  # bookings whose farmers were told so
    _slot_seen: int = -1
    neighbours: dict = field(default_factory=dict)  # pump id -> cluster.Neighbour
    joined: dict[str, str] = field(default_factory=dict)  # visitor's phone -> the farmer it plays
    autoplay: bool = False
    speed: float = 60.0
    _display_scen: list = field(default_factory=list)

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
                                            db.Booking.status.in_(["confirmed", "paid", "running"])).all():
            f = s.get(db.Farmer, b.farmer_id)
            left = max(b.m3_requested - b.m3_delivered, 0.0)
            if left <= 0.05 or (not b.paid and b.id in self.released):
                continue
            p = s.get(db.Plot, b.plot_id)
            # When cloud leaves too little sun, a field that is half watered is finished first, then water that is paid
            # for, then water that is only held.
            started = b.paid and b.m3_delivered > 0.05
            prio = 1.0 + (0.5 if p and p.stage == "mid" else 0.0) + (1.0 if b.paid else 0.0) + (1.0 if started else 0.0)
            out.append(Request(b.id, b.farmer_id, left, prio, due_today=b.paid, tenant=bool(f and f.tenant)))
        return out

    def scenarios_now(self) -> list[Scenario]:
        q10, q50, q90 = self.q10.copy(), self.q50.copy(), self.q90.copy()
        if self.cloud_applied:
            # Nowcast after 13:40: the afternoon follows the observed sky; band narrows around it.
            k0 = self.slot_index()
            obs = self.pv_actual
            q50[k0:] = obs[k0:]
            q10[k0:] = obs[k0:] * 0.85
            q90[k0:] = np.minimum(obs[k0:] * 1.12, self.q90[k0:])
        return [Scenario("P10", 0.3, q10), Scenario("P50", 0.4, q50), Scenario("P90", 0.3, q90)]

    def build_input(self, s, freeze_from_now: bool = False, extra: list[Request] | None = None,
                    hold: bool = True, water_first: bool = False) -> PlanInput:
        """Plan input from the bookings and the current forecast. Past slots get zero sun in the copy the
        solver sees; the display and the plan-diff explainer keep the real forecast (self.scenarios).

        `hold` keeps every time already promised to a farmer: a new booking only gets sun that is still free. Only a
        change in the weather re-plans without it. `water_first`: even the machine that is due now makes room, because
        the pump stood still and a farmer is owed water."""
        self._sync_meter(s)
        reqs = self._requests(s) + list(extra or [])
        scen = self.scenarios_now()
        solver_scen = [Scenario(x.name, x.prob, x.pv_kw.copy()) for x in scen]
        frozen: dict[int, str] = {}
        now_k = max(self.slot_index(), 0)
        ids = {r.id for r in reqs}
        if freeze_from_now and self.plan is not None:
            for t in range(min(now_k, N_SLOTS)):
                frozen[t] = "idle"
                for sc in solver_scen:
                    sc.pv_kw[t] = 0.0
            # Freeze the running slot and the next one (60 min) so nobody is moved at the last moment. A slot whose
            # farmer cancelled or did not pay is free again, and so is the next slot if nothing was planned in it.
            for t in range(now_k, min(now_k + 60 // SLOT_MIN, N_SLOTS)):
                a = self.plan.slots[t].action
                if water_first and not a.startswith("req:"):
                    continue
                if not (a.startswith("req:") and a[4:] not in ids or a == "idle" and t > now_k):
                    frozen[t] = a
        if hold and self.plan is not None:
            for t in range(now_k, N_SLOTS):
                a = self.plan.slots[t].action
                if a.startswith("req:") and a[4:] in ids:
                    frozen[t] = a
        op = [k for k in range(N_SLOTS) if 7 * 60 <= DAY_START_H * 60 + k * SLOT_MIN < 17 * 60]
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
                        battery_value_rs_per_kwh=C.get("battery_pack_rs_per_charge") / C.get("battery_pack_kwh")),
            budget_remaining_m3=self.budget.remaining(datetime.fromisoformat(self.day).date()),
            operator_slots=op, frozen=frozen or None, time_limit_s=8.0, water_early=1.0,
            changeover_rs=20.0,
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

    def _unreceipted_m3(self) -> float:
        """Water of the running booking that has no receipt yet (the season budget counts receipts)."""
        if self.edge is None or self.edge.active is None or self.edge.active.booking_id is None:
            return 0.0
        from .ledger_service import receipted

        with db.session() as s:
            return max(self.edge.delivered_m3.get(self.edge.active.booking_id, 0.0)
                       - receipted(s, self.edge.active.booking_id)[0], 0.0)

    def solve_plan(self, reason: str = "initial", freeze_from_now: bool = False, cause: str = "bookings") -> dict:
        """Plan again. Times already promised stay where they are unless the weather changed. `cause`: bookings, weather
        or standstill."""
        with self.lock, db.session() as s:
            inp = self.build_input(s, freeze_from_now, hold=cause != "weather", water_first=cause == "standstill")
        plan = solve(inp)
        return self.adopt(plan, inp, reason, self._display_scen, cause)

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
                                                         c["new_slots"], cause=because, done=done, step=SLOT_MIN)
                    kept.append(c)
                if weather:
                    kept += self._less_water(old_plan, plan, future_m3, {c["subject"] for c in kept}, names, because)
                for c in kept:
                    if (b := bookings.get(c["subject"])) is not None:  # what is left for tomorrow after today's new time
                        c["rest_m3"] = round(max(b.m3_requested - b.m3_delivered - c.get("new_m3", 0.0), 0.0), 1)
                changes = kept
                self.diffs.append({"version": self.plan_version, "at": self.clock.strftime("%H:%M"), "reason": reason,
                                   "changes": changes})
            self._push_edge_plan()
            summary = self.plan_summary()
            self.bus.publish(self.clock.isoformat(), "plan", {"version": self.plan_version, "reason": reason,
                                                              "changes": changes, "summary": summary})
            return {"version": self.plan_version, "status": plan.status, "solve_s": round(plan.solve_s, 3),
                    "mip_gap": plan.mip_gap, "changes": changes, "summary": summary}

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
        left = self.budget.remaining(datetime.fromisoformat(self.day).date()) - self._unreceipted_m3()
        ep = EdgePlan(self.pump_id, self.plan_version, slots, left, self.load_day_kwh()).to_json()
        self.edge.receive_plan(ep)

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
            hhmm = self.clock.strftime("%H:%M")
            if self.slot_index() != self._slot_seen:
                self._slot_seen = self.slot_index()
                self._release_unpaid(self._slot_seen)
                if self.stood_since is not None:
                    self._tell_it_stopped()
                if self._slot_seen >= N_SLOTS:
                    self.edge.finish_day(self.clock)
                    self._owed_tomorrow()
            if not self.cloud_applied and hhmm >= CLOUD_AT:
                self.cloud_applied = True
                self.bus.publish(self.clock.isoformat(), "nowcast", {
                    "message": "Forecast band dropped: afternoon sun now tracking below P10",
                    "slots_affected": [self.slot_label(k) for k in range(self.slot_index(), N_SLOTS)
                                       if self.pv_actual[k] < 0.9 * self.q50[k] and self.q50[k] > 0.3]})
                res = self.solve_plan(reason=f"cloud at {CLOUD_AT}", freeze_from_now=True, cause="weather")
                self._callbacks_for(res["changes"])
            self._at_controller(self.edge.step)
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

    # ---------------- a machine that stands still ----------------
    def stop_machine(self) -> None:
        """A person at the pump says stop. It holds until start_again()."""
        self._at_controller(self.edge.stop)

    def start_again(self) -> None:
        """The cause is fixed and everybody is clear: reset the drive and plan what is left of the day."""
        self._at_controller(self.edge.acknowledge)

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

    def _runs_again(self) -> None:
        """Whoever lost their time gets the next free sun, before the mill, and hears it on the phone."""
        since, self.stood_since = self.stood_since, None
        waiting, self.waiting = self.waiting, []
        if since is None or self.slot_index() >= N_SLOTS:
            return
        if self.clock > since:
            res = self.solve_plan(reason=f"stood still {since:%H:%M} to {self.clock:%H:%M}", freeze_from_now=True, cause="standstill")
            self._callbacks_for([c for c in res["changes"] if c.get("subject") not in waiting])
        for bid in waiting:
            self._tell_new_time(bid)

    def _tell_new_time(self, bid: str) -> None:
        from .agents.saathi import fmt_range

        mine = [sp for sp in self.plan.slots[self.slot_index():] if sp.action == f"req:{bid}"]
        with db.session() as s:
            b = s.get(db.Booking, bid)
        left = b.m3_requested - b.m3_delivered
        today = min(sum(sp.water_m3.get("P50", 0.0) for sp in mine), left)
        change = {"kind": "again" if mine else "tomorrow", "subject": bid, "new_m3": round(today, 1), "rest_m3": round(left - today, 1)}
        if not mine:
            self._call(b.farmer_id, "callback_again_tomorrow", change)
            return
        when = fmt_range([self.slot_label(sp.slot) for sp in mine])
        now = self.clock.strftime("%H:%M")
        when = now + when[5:] if when[:5] < now else when
        self._call(b.farmer_id, "callback_again_partial" if left - today > 2 else "callback_again", change,
                   new=when, today=round(today), rest=round(left - today))

    def _owed_tomorrow(self) -> None:
        """The day ended while the machine stood still."""
        waiting, self.waiting = self.waiting, []
        for bid in waiting:
            with db.session() as s:
                b = s.get(db.Booking, bid)
            self._call(b.farmer_id, "callback_again_tomorrow", {"kind": "tomorrow", "subject": bid})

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

    def paid(self, booking_id: str) -> None:
        """Payment arrived: a booking that had lost its held time gets the next free sun."""
        with db.session() as s:
            b = s.get(db.Booking, booking_id)
            waiting = b is not None and b.day == self.day and b.pump_id == self.pump_id and (
                booking_id in self.released or b.slot_start is None)
        self.released.discard(booking_id)
        if waiting:
            self.solve_plan(reason=f"{booking_id} paid", freeze_from_now=self.slot_index() > 0)
        else:
            self._push_edge_plan()

    def _on_edge_event(self, ev: dict) -> None:
        from .ledger_service import record_load_receipt, record_water_receipt

        typ = ev.get("type")
        self.bus.publish(self.clock.isoformat(), "edge", ev)
        if typ in ("stopped", "drive_fault", "dry_run_cutoff") and self.stood_since is None:
            self.stood_since = self.clock
            self._tell_it_stopped()
        if typ == "acknowledged":
            self._runs_again()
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
                                         datetime.fromisoformat(ev["ts"]))
                if r is not None:
                    self.budget.record(datetime.fromisoformat(self.day).date(), r["m3"])
                    self.bus.publish(self.clock.isoformat(), "receipt", r)
            if done and self.plan is not None and any(
                    sp.action == f"req:{ev['booking_id']}" for sp in self.plan.slots[self.slot_index():]):
                # Finished ahead of plan: the rest of the held time is free for the next farmer or the mill.
                res = self.solve_plan(reason=f"{ev['booking_id']} finished early", freeze_from_now=True)
                self._callbacks_for([c for c in res["changes"] if c.get("subject") != ev["booking_id"]])

    def _callbacks_for(self, changes: list[dict]) -> None:
        from .agents.saathi import callback_message

        with db.session() as s:
            for c in changes:
                if c["kind"] not in ("moved", "dropped", "added", "less") or not c.get("household"):
                    continue
                f = s.get(db.Farmer, c["household"])
                if f is None:
                    continue
                self._ring(f, callback_message(f, c, self.clock.strftime("%H:%M")), c)

    def _call(self, farmer_id: str, key: str, change: dict, **kw: Any) -> None:
        """Phone a farmer with one of the standard messages."""
        from .agents import i18n

        with db.session() as s:
            f = s.get(db.Farmer, farmer_id)
        if f is not None:
            self._ring(f, i18n.say(key, f.language, name=f.display_name.split()[0], **kw), change)

    def _ring(self, f: db.Farmer, text: str, change: dict) -> None:
        cb = {"at": self.clock.strftime("%H:%M"), "farmer_id": f.id, "name": f.display_name,
              "language": f.language, "channel": "ivr_callback", "text": str(text), "text_en": getattr(text, "en", None),
              "change": change}
        self.callbacks.append(cb)
        self.bus.publish(self.clock.isoformat(), "callback", cb)

    def snapshot(self) -> dict[str, Any]:
        p = self.plan
        with db.session() as s:
            bookings = {b.id: b for b in s.query(db.Booking).filter(db.Booking.day == self.day).all()}
            farmers = {f.id: f for f in s.query(db.Farmer).all()}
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
            "day": self.day, "clock": self.clock.strftime("%H:%M"), "plan_version": self.plan_version,
            "cloud_applied": self.cloud_applied, "slots": slots,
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


def reset_state() -> VillageState:
    """Build the base village's day again (its database is restored by the caller)."""
    global _STATE
    old = _STATE
    _STATE = build_state()
    if old is not None:
        old.bus.take_over(_STATE)
    return _STATE


def remember_morning() -> None:
    """Keep the base village's first plans so that opening a private village does not solve them again."""
    from . import cluster

    st = get_state()
    _INITIAL.update(plan=deepcopy(st.plan), input=st.plan_input, scenarios=st.scenarios,
                    neighbours={k: deepcopy(n.plan) for k, n in cluster.neighbours().items()})


def build_state(start_hhmm: str = "06:00", from_initial: bool = False) -> VillageState:
    proof = load_proof()
    d = proof["demo_day"]
    day = d["date"]
    st = VillageState(
        day=day,
        pv_actual=half_hour_series(d["pv_actual_kw"]), q10=half_hour_series(d["pv_q10_kw"]),
        q50=half_hour_series(d["pv_q50_kw"]), q90=half_hour_series(d["pv_q90_kw"]),
        clock=datetime.fromisoformat(f"{day}T{start_hhmm}"),
    )
    t0 = time.monotonic()
    st.model = AltivarModel(pump=default_pump(), pv_kw=lambda now: st.pv_now(),
                            clock=lambda: (st.clock - datetime.fromisoformat(f"{day}T00:00")).total_seconds())
    _ = t0
    drive = InProcessAltivar(st.model)
    st.edge = EdgeController(st.pump_id, drive, settings().edge_secret.encode(), st.uplink,
                             output=Changeover(drive, SimContactors()),
                             charger=SimCharger(spare_kw=lambda: st.pv_now() - st.model.power_kw, clock=st.model.clock))
    # Budget used so far this season, from the ledger.
    with db.session() as s:
        used = sum(r.m3 for r in s.query(db.LedgerRow).filter(db.LedgerRow.kind == "water", db.LedgerRow.pump_id == st.pump_id,
                                                             db.LedgerRow.start < day).all()
                   if r.start[:4] == day[:4] and r.start[5:7] in ("01", "02", "03", "04", "05", "06")
                   and int(r.start[5:7]) >= 3)
        st.budget.used_m3["zaid"] = min(used, st.budget.season_cap("zaid"))
    if from_initial and _INITIAL:
        from .cluster import Neighbour

        st.adopt(deepcopy(_INITIAL["plan"]), _INITIAL["input"], "initial", _INITIAL["scenarios"])
        st.neighbours = {k: Neighbour(k, deepcopy(p), 1) for k, p in _INITIAL["neighbours"].items()}
    else:
        st.solve_plan("initial")
    return st
