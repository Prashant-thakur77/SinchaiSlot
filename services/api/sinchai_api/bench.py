"""The bench: a real small pump on two ESP32 boards plays pump P1 (docs/bench.md, services/edge/bench).

A booking takes hours in the village and minutes on the bench, so a run is one slot of a few minutes on the real clock with the
booking's own number and volume. Its unlock code is therefore the one the farmer got. The plan goes to the board ahead of time and
the board starts and stops the pump by its own clock: the network may be gone by then.

When the run is over the village gets its receipt. The bench measured real millilitres and real minutes; the village counts cubic metres
and hours. The receipt takes the share of the booked time that the pump really ran, and is written as an estimate and not as metered
water. What the bench measured is shown beside it and never mixed with it.

One table, one run at a time, whatever village it comes from. Only the last messages are kept, in memory.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sinchai_edge.signing import sign_command, sign_plan

from . import bridge, db, villages
from .settings import settings

log = logging.getLogger("sinchai.bench")
IST = ZoneInfo("Asia/Kolkata")  # the boards keep this time, wherever the laptop is
HEARD_S = 6.0  # without a message for this long the board counts as not connected
LEAD_S = 8.0  # the plan has to be at the board this long before the pump starts
OVER_S = 15.0  # after the end of the slot without a word from the board
WHOLE = 0.97  # the pump starts and stops on a ramp, so nearly the whole time is the whole booking
TEST = "BENCH-TEST"
TEST_M3 = 1000.0
STOPS = {"dry_run": "the well is empty", "drive_fault": "the drive reported a fault", "drive_setup": "the drive is not set up",
         "changeover": "the switch to the pump failed"}
FAULTS = {100: "the well is empty (float switch)", 17: "the pump takes too much current: is it stuck?"}


class Refused(ValueError):
    """What the operator reads when the bench does not do it."""


def _tick() -> float:
    return time.monotonic()


def _now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


def _time(v: Any) -> datetime:
    try:
        return datetime.fromisoformat(v).replace(tzinfo=None)
    except (TypeError, ValueError):
        return _now()


class Bench:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self._fresh = threading.Event()  # set by every reading
        self.clear()

    def clear(self) -> None:
        self.reading: dict = {}  # the last `bench` message
        self.heard_at = -1e9
        self.run: dict | None = None
        self.log: list[dict] = []
        self.trip: str | None = None
        self._version = 0
        self._timed_at = -1e9

    # ---------------------------------------------------------------- to the board
    def _plan(self, slots: list[dict], m3: float = 0.0) -> int:
        self._version = max(int(time.time()), self._version + 1)  # a board takes only a newer one, also after a restart of the API
        pump = settings().pump_id
        plan = {"pump_id": pump, "version": self._version, "budget_remaining_m3": m3 + 100.0, "load_kwh": {}, "slots": slots}
        bridge.send(pump, "plan", sign_plan(settings().edge_secret.encode(), plan))
        return self._version

    def _set_clock(self) -> None:
        """The board needs no internet for the time: it gets the laptop's. It keeps local time as if it were UTC."""
        self._timed_at = _tick()
        pump = settings().pump_id
        local = int(_now().replace(tzinfo=UTC).timestamp())
        bridge.send(pump, "cmd", sign_command(settings().edge_secret.encode(), pump, "time", local))

    def _ready(self) -> None:
        if not settings().bench:
            raise Refused("Bench mode is off. Start the app with: make bench")
        if not bridge.connected():
            raise Refused("The app has no connection to its message broker. Start it with: make bench")
        if _tick() - self.heard_at > HEARD_S:
            raise Refused("The controller (ESP32 A) is not connected. Is it on, and on the same Wi-Fi as this laptop?")

    def send(self, booking_id: str | None, wait_min: int, minutes: int, ask_code: bool) -> dict:
        """Give the pump one slot: from the full minute after `wait_min` minutes at most, for so many minutes."""
        with self.lock:
            self._ready()
            if self.run and not self.run["over"]:
                raise Refused("The pump still has a job. Cancel it or let it finish first.")
            if self.reading.get("held") or self.reading.get("tripped"):
                raise Refused("The pump is stopped. Look at it, then press Reset.")
            if self.reading.get("phase") == "silent":
                raise Refused("ESP32 A does not hear ESP32 B. Check the RS-485 cable and the power of B.")
            job = self._booking(booking_id, ask_code) if booking_id else {"booking_id": TEST, "m3": TEST_M3, "farmer": None}
            now = _now()
            start = now.replace(second=0, microsecond=0) + timedelta(minutes=wait_min)
            if (start - now).total_seconds() < LEAD_S:
                start += timedelta(minutes=1)
            end = start + timedelta(minutes=minutes)
            self._set_clock()
            self._plan([])  # the board keeps a booking unlocked across plans; a new take begins locked
            code = bool(ask_code and booking_id)
            version = self._plan([{"start": start.isoformat(timespec="minutes"), "end": end.isoformat(timespec="minutes"), "kind": "water",
                                   "booking_id": job["booking_id"], "m3": job["m3"], "paid": not code}], job["m3"])
            self.trip = None
            self.run = {**job, "village": villages.current(), "version": version, "start": start, "end": end, "ask_code": code,
                        "accepted": False, "unlocked": not code, "wrong_code": False, "from": None, "started": None, "stopped": None, "ran_s": 0.0,
                        "litres0": None, "litres": None, "over": False, "why": None, "receipt": None, "note": None}
            self._say(f"Sent to the pump: {start:%H:%M} to {end:%H:%M}")
            return self.status()

    def _booking(self, booking_id: str, ask_code: bool) -> dict:
        from .state import get_state

        st = get_state()
        with st.lock, db.session() as s:
            b = s.get(db.Booking, booking_id)
            if b is None or b.day != st.day:
                raise Refused("There is no such booking today.")
            if b.pump_id != settings().pump_id:
                raise Refused(f"This booking is at pump {b.pump_id}; the bench is pump {settings().pump_id}.")
            if b.status not in db.OPEN:
                raise Refused(f"This booking is {b.status} already.")
            if not b.paid and not ask_code:
                raise Refused("This booking is not paid yet, so its water stays off.")
            if not b.slot_start or not b.slot_end:
                raise Refused("This booking has no time today.")
            if st.edge and st.edge.active and st.edge.active.booking_id == b.id:
                raise Refused("The simulated pump runs this booking right now. Press Reset at the top, or take another booking.")
            f = s.get(db.Farmer, b.farmer_id)
            today = st.plan.served_m3.get(b.id, {}).get("P50", 0.0) if st.plan else 0.0
            return {"booking_id": b.id, "m3": b.m3_requested, "farmer": f.display_name if f else None, "slot": [b.slot_start, b.slot_end], "day": b.day,
                    "today_m3": round(min(today or b.m3_requested, b.m3_requested - b.m3_delivered), 1)}

    def cancel(self) -> dict:
        """Take the job back. A pump that runs stops on its ramp, and nothing has to be reset."""
        with self.lock:
            self._ready()
            self._plan([])
            if self.run and not self.run["over"]:
                self._say("Taken back")
                if self.run["from"] is None:
                    self._end("cancelled", receipt=self.run["ran_s"] > 0)
                else:
                    self.run["why"] = "cancelled"  # over when the board says that the pump stopped
            return self.status()

    def stop(self) -> dict:
        """Stop now, and stay stopped until somebody presses Reset. Goes out whatever else is wrong."""
        if not settings().bench:
            raise Refused("Bench mode is off. Start the app with: make bench")
        with self.lock:
            bridge.send(settings().pump_id, "cmd", {"type": "stop"})
            self._plan([])  # so that nothing starts after the reset
            self._say("Stop pressed")
            if self.run and not self.run["over"]:
                self.run["why"] = "stopped by the operator"  # over when the board says that the pump stopped
                if self.run["from"] is None:
                    self._end(self.run["why"], receipt=self.run["ran_s"] > 0)
            return self.status()

    def reset(self) -> dict:
        with self.lock:
            self._ready()
            n = self.reading.get("stop_n")
            if not isinstance(n, int) or not (self.reading.get("held") or self.reading.get("tripped")):
                raise Refused("The pump is not stopped, there is nothing to reset.")
            self._plan([])
            pump = settings().pump_id
            bridge.send(pump, "cmd", sign_command(settings().edge_secret.encode(), pump, "reset_fault", n))
            self._say("Reset sent")
            return self.status()

    # ---------------------------------------------------------------- from the board
    def heard(self, kind: str, msg: dict) -> None:
        with self.lock:
            self.heard_at = _tick()
            if kind == "bench":
                self._reading(msg)
            elif kind == "event":
                self._event(msg)

    def _reading(self, msg: dict) -> None:
        self.reading = msg
        if msg.get("clock") is False and _tick() - self._timed_at > 5:
            self._set_clock()
        self._fresh.set()
        r, litres, last = self.run, msg.get("litres"), msg.get("last")
        # The final litres of a run whose end was not heard, because the network was gone.
        if r and r["started"] and msg.get("flow_fitted", True) and isinstance(last, dict) and last.get("booking_id") == r["booking_id"] \
                and isinstance(last.get("litres"), int | float):
            r["litres"] = round(max(last["litres"] - (r["litres0"] or 0.0), r["litres"] or 0.0), 3)
        if r is None or r["over"] or msg.get("booking_id") != r["booking_id"] or msg.get("plan_version") != r["version"]:
            return
        if isinstance(litres, int | float) and msg.get("flow_fitted", True):
            if r["litres0"] is None:  # the board counts on when the same booking is played again
                r["litres0"] = litres if r["started"] is None else 0.0
            r["litres"] = round(max(litres - r["litres0"], 0.0), 3)

    def _event(self, ev: dict) -> None:
        typ, r = ev.get("type"), self.run
        mine = r is not None and not r["over"] and ev.get("booking_id") == r["booking_id"]
        if typ == "plan_accepted" and r and ev.get("version") == r["version"]:
            r["accepted"] = True
            self._say("The controller has the plan")
        elif typ == "plan_refused":
            why = "the secret on the board is another one: run make bench-setup again" if ev.get("why") == "signature" else ev.get("why")
            self._say(f"The controller refused the plan: {why}")
            if r and ev.get("version") == r["version"]:
                self._end(f"the controller refused the plan: {why}")
        elif typ == "unlocked" and mine:
            r["unlocked"], r["wrong_code"] = True, False
            self._say("The code is right: unlocked")
        elif typ == "unlock_rejected":
            if r and not r["over"]:
                r["wrong_code"] = True
            self._say({"wait": "Too many wrong codes: the keypad waits five minutes", "used": "This code was used already"}.get(ev.get("why", ""), "Wrong code"))
        elif typ == "slot_started" and mine:
            r["from"] = _time(ev.get("ts"))
            r["started"] = r["started"] or r["from"]
            r["stopped"] = None
            self._say("Pump on")
        elif typ == "slot_completed" and mine:
            r["stopped"] = _time(ev.get("ts"))
            r["ran_s"] += max((r["stopped"] - (r["from"] or r["stopped"])).total_seconds(), 0.0)
            r["from"] = None
            self._say("Pump off")
            if r["why"] or self.trip or r["stopped"] >= r["end"] - timedelta(seconds=2):
                self._end(r["why"] or self.trip or "done", receipt=True)
        elif typ in ("drive_fault", "dry_run_cutoff", "drive_not_set_up"):
            self.trip = FAULTS.get(ev.get("lft"), STOPS["drive_fault"] + f" ({ev.get('lft')})") if typ == "drive_fault" else \
                STOPS["dry_run"] if typ == "dry_run_cutoff" else f"{STOPS['drive_setup']}: {ev.get('setting')}"
            self._say(f"Stopped by itself: {self.trip}")
            self._plan([])  # a person looks first; after the reset nothing starts by itself
            if r and not r["over"] and r["from"] is None:
                self._end(self.trip, receipt=r["ran_s"] > 0)
        elif typ == "drive_silent":
            self._say("ESP32 A does not hear ESP32 B any more")
        elif typ == "drive_answers":
            self._say("ESP32 B answers again")
        elif typ == "acknowledged":
            self.trip = None
            self._say("Reset: the pump may run again")
        elif typ == "reset_refused":
            self._say("Not reset: the stop is still pressed")
        elif typ == "boot":
            self._say("The controller started")

    def _say(self, text: str) -> None:
        self.log.append({"at": f"{_now():%H:%M:%S}", "text": text})
        del self.log[:-40]

    # ---------------------------------------------------------------- the end of a run
    def _end(self, why: str, receipt: bool = False) -> None:
        r = self.run
        if r is None or r["over"]:
            return
        r["over"], r["why"] = True, why
        if not receipt or r["booking_id"] == TEST:
            return
        r["note"] = "writing the receipt"
        self._fresh.clear()
        # Planning the rest of the village's day takes seconds, and this is the thread that hears the broker.
        threading.Thread(target=self._settle, args=(r,), daemon=True, name="bench-receipt").start()

    def _settle(self, r: dict) -> None:
        self._fresh.wait(4)  # the reading after the end has the last of the water
        with self.lock:
            if self.reading.get("flow_fitted", True) and not r["litres"]:
                r["note"] = "The flow sensor counted no water, so there is no receipt."
                self._say(r["note"])
                return
        try:
            made = self._receipt(r)
            note = None if made else "The village has no such booking any more, so there is no receipt."
        except Exception:  # noqa: BLE001 - the pump has run; the page has to say what became of the receipt
            log.exception("no receipt for %s", r["booking_id"])
            made, note = None, "The receipt could not be written; the server's log says why."
        with self.lock:
            r["receipt"], r["note"] = made, note
            self._say(f"Receipt {made['receipt_id']}: {made['m3']:.1f} m3 for the village" if made else str(note))

    def _receipt(self, r: dict) -> dict | None:
        from sinchai_devices.physics import default_pump

        from .state import get_state

        share = r["ran_s"] / (r["end"] - r["start"]).total_seconds()
        share = 1.0 if share >= WHOLE else share
        start, end = (datetime.fromisoformat(f"{r['day']}T{t}") for t in r["slot"])
        end = start + (end - start) * share
        pump = default_pump()
        with villages.inside(r["village"]):
            st = get_state()
            with st.lock:
                with db.session() as s:
                    b = s.get(db.Booking, r["booking_id"])
                    if b is None or st.day != r["day"] or b.status not in db.OPEN or not b.paid and not r["unlocked"]:
                        return None
                    before = b.m3_delivered
                m3 = round(before + min(r["today_m3"] * share, pump.q_rated_m3h * (end - start).total_seconds() / 3600), 3)
                kwh = round(m3 / pump.q_rated_m3h * pump.rated_kw, 3)
                if st.edge is not None:  # the simulated pump goes on from here when the village's day is played
                    st.edge.delivered_m3[r["booking_id"]] = st.edge.told_m3[r["booking_id"]] = m3
                    st.edge.kwh_by_booking[r["booking_id"]] = kwh
                st._on_edge_event({"type": "slot_completed", "booking_id": r["booking_id"], "m3": m3, "kwh": kwh, "start": start.isoformat(),
                                   "ts": end.isoformat(), "method": "drive-estimate", "bench": True})
            with db.session() as s:
                row = s.query(db.LedgerRow).filter(db.LedgerRow.booking_id == r["booking_id"]).order_by(db.LedgerRow.seq.desc()).first()
                return None if row is None else {"receipt_id": row.receipt_id, "m3": round(row.m3, 1), "amount_rs": round(row.amount_rs, 0),
                                                 "start": row.start[11:16], "end": row.end[11:16], "hash": row.hash}

    # ---------------------------------------------------------------- for the page
    def _look(self) -> None:
        """What only the clock can tell."""
        r = self.run
        if r is None or r["over"] or _now() < r["end"] + timedelta(seconds=OVER_S):
            return
        if r["from"] is not None:
            self._end("the controller has not said that the pump stopped: look at it")
        elif r["ran_s"] > 0:
            self._end("the pump stopped before the end", receipt=True)
        else:
            self._end("nobody typed the code in time" if not r["unlocked"] else "the pump did not start")

    def status(self) -> dict:
        with self.lock:
            self._look()
            now, r, m = _now(), self.run, self.reading
            online = _tick() - self.heard_at <= HEARD_S
            stopped = online and bool(m.get("held") or m.get("tripped"))
            out: dict[str, Any] = {
                "on": settings().bench, "usb": bool(settings().bench_usb), "broker": bridge.connected(), "online": online, "now": now.isoformat(timespec="seconds"),
                "board": m.get("board") if online else None, "drive": online and m.get("phase") != "silent" and bool(m),
                "stopped": stopped, "stopped_why": (self.trip or STOPS.get(m.get("tripped") or "", "stopped by a person")) if stopped else None,
                "reading": {k: m.get(k) for k in ("float_water", "float_fitted", "flow_fitted", "ma", "mv", "ml_min", "pwm_pct", "sun_pct", "rssi")} if online else None,
                "log": self.log[-12:], "run": None}
            if r:
                running = r["from"] is not None and not r["over"]
                phase = "over" if r["over"] else "running" if running else "sent" if not r["accepted"] else "locked" if not r["unlocked"] else \
                    "waiting" if now < r["start"] else "starting"
                left = (r["end"] if running or phase == "starting" or now >= r["start"] else r["start"]) - now
                out["run"] = {
                    "phase": phase, "booking_id": r["booking_id"], "test": r["booking_id"] == TEST, "farmer": r["farmer"], "ask_code": r["ask_code"],
                    "wrong_code": r["wrong_code"], "start": r["start"].isoformat(), "end": r["end"].isoformat(), "left_s": max(int(left.total_seconds()), 0),
                    "total_s": int((r["end"] - r["start"]).total_seconds()), "slot": r.get("slot"), "today_m3": r.get("today_m3"),
                    "started": f"{r['started']:%H:%M:%S}" if r["started"] else None, "stopped": f"{r['stopped']:%H:%M:%S}" if r["stopped"] else None,
                    "ran_s": round(r["ran_s"] + ((now - r["from"]).total_seconds() if running else 0.0)), "litres": r["litres"],
                    "why": r["why"], "done": r["why"] == "done", "receipt": r["receipt"], "note": r["note"]}
            return out


BENCH = Bench()
