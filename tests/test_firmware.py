"""The ESP32 firmware binary against the same rules as the Python edge.

Each test runs the compiled firmware in the ESP32 emulator, talking Modbus RTU to the Altivar simulator
(tests/firmware_bench.py). Skipped when the firmware is not built or the emulator is not installed.
`make firmware-evidence` runs them and writes reports/firmware.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from firmware_bench import BUILD, SCALE, Bench, available
from sinchai_devices.adapter import InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel
from sinchai_edge.controller import EdgeController, MemoryUplink, unlock_code

SECRET = "test-secret"
T0 = datetime(2024, 12, 10, 10, 0)
RESULTS: list[dict] = []

why_not = available()
pytestmark = pytest.mark.skipif(why_not is not None, reason=why_not or "")


def slot(b="B1", m3=10.0, paid=False, start=T0, minutes=60, kind="water"):
    return {"start": start.isoformat(timespec="minutes"), "end": (start + timedelta(minutes=minutes)).isoformat(timespec="minutes"),
            "kind": kind, "booking_id": b, "m3": m3, "paid": paid}


def plan(version=1, budget=100.0, slots=None):
    return {"pump_id": "P1", "version": version, "budget_remaining_m3": budget, "slots": slots or [slot()]}


def python_edge(p: dict, minutes: float, pv: float = 4.0) -> EdgeController:
    clk = {"t": T0}
    model = AltivarModel(pv_kw=lambda t: pv, clock=lambda: (clk["t"] - T0).total_seconds())
    ec = EdgeController("P1", InProcessAltivar(model), SECRET.encode(), MemoryUplink())
    ec.receive_plan(json.loads(json.dumps(p)))
    for _ in range(int(minutes * 6)):
        clk["t"] += timedelta(seconds=10)
        ec.step(clk["t"])
    return ec


@pytest.fixture
def bench(tmp_path):
    b = Bench(tmp_path)
    b.power_on()
    b.cmd(type="provision", secret=SECRET)
    b.wait(lambda: b.count("provisioned") == 1, 10, "provisioned")
    b.set_clock(T0)
    yield b
    b.close()


def accept(b: Bench, p: dict) -> None:
    n = b.count("plan_accepted")
    for attempt in range(3):  # the serial stand-in has no delivery guarantee; MQTT QoS 1 would redeliver like this
        b.send("plan", p)
        try:
            return b.wait(lambda: b.count("plan_accepted") > n, 5, "plan_accepted")
        except AssertionError:
            if attempt == 2:
                raise


def simulated(minutes: float) -> float:
    return minutes * 60 / SCALE


def record(rule: str, **numbers) -> None:
    RESULTS.append({"rule": rule, "passed": True, **numbers})


@pytest.fixture(scope="module", autouse=True)
def evidence():
    yield
    out = os.getenv("FIRMWARE_EVIDENCE")
    if out and RESULTS:
        Path(out).write_text(json.dumps({
            "what": "ESP32 firmware binary run in the ESP32 emulator, Modbus RTU to the simulated Altivar drive",
            "not_shown": "No physical board or drive. The emulator has no radio, so messages use the serial port instead of Wi-Fi.",
            "firmware_sha256": hashlib.sha256((BUILD / "firmware.bin").read_bytes()).hexdigest(),
            "firmware_bytes": (BUILD / "firmware.bin").stat().st_size, "time_scale": SCALE, "results": RESULTS}, indent=1) + "\n")


def test_no_clock_no_pumping(tmp_path):
    b = Bench(tmp_path)
    try:
        b.power_on()
        accept(b, plan(slots=[slot(paid=True)]))
        time.sleep(4)
        assert b.model.state != "operation_enabled" and b.count("slot_started") == 0
    finally:
        b.close()
    record("With no clock the pump stays off")


def test_code_unlocks_once_and_stops_at_the_booked_volume(bench):
    p = plan(slots=[slot(m3=10.0)])
    accept(bench, p)
    time.sleep(simulated(3))
    assert bench.model.state != "operation_enabled", "unpaid slot must not run"
    code = unlock_code(SECRET.encode(), "P1", "B1", 10.0, 0)
    bench.cmd(type="unlock", booking_id="B1", code="000000000")
    bench.wait(lambda: bench.count("unlock_rejected") == 1, 10, "reject")
    bench.cmd(type="unlock", booking_id="B1", code=code)
    bench.wait(lambda: bench.count("unlocked") == 1, 10, "unlock")
    bench.cmd(type="unlock", booking_id="B1", code=code)
    bench.wait(lambda: bench.count("unlock_rejected") == 2, 10, "replay rejected")
    bench.wait(lambda: bench.count("slot_completed") == 1, 60, "slot_completed")
    done = bench.events("slot_completed")[0]
    p["slots"][0]["paid"] = True
    py = python_edge(p, 45)
    assert done["m3"] == pytest.approx(py.delivered_m3["B1"], abs=0.4)
    assert bench.model.state != "operation_enabled"
    record("An unpaid slot does not run; a code works once; the pump stops at the booked volume",
           booked_m3=10.0, firmware_m3=round(done["m3"], 2), python_edge_m3=round(py.delivered_m3["B1"], 2),
           firmware_kwh=round(done["kwh"], 2), python_edge_kwh=round(py.kwh_by_booking["B1"], 2))


def test_link_down_keeps_pumping_and_receipts_arrive_later(bench):
    accept(bench, plan(slots=[slot(m3=8.0, paid=True)]))
    bench.cmd(type="link", up=False)
    time.sleep(0.5)
    n = len(bench.messages)
    bench.wait(lambda: bench.model.state == "operation_enabled", 15, "pump running offline")
    bench.wait(lambda: bench.model.state != "operation_enabled", 45, "pump stopped offline")
    time.sleep(1)
    assert len(bench.messages) == n, "nothing leaves the board while the link is down"
    for _ in range(3):  # a line on the serial stand-in can be lost; a real link would simply come back
        bench.cmd(type="link", up=True)
        try:
            bench.wait(lambda: bench.count("slot_completed") == 1, 6, "receipt after reconnect")
            break
        except AssertionError:
            pass
    kinds = [e["type"] for e in bench.events()]
    assert kinds.index("slot_started") < kinds.index("slot_completed")
    done = bench.events("slot_completed")[0]
    bench.wait(lambda: bench.telemetry()[-1]["ts"] > done["ts"][:16], 15, "newer telemetry")
    came = bench.telemetry()[-1]["ts"]
    assert done["start"][:15] == "2024-12-10T10:0" and done["start"] < done["ts"][:16] < came, "stamped when it happened, not when sent"
    record("With the link down the paid slot still runs, and its receipt is sent on reconnect with the time the water ran",
           booked_m3=8.0, firmware_m3=round(done["m3"], 2), ran=f"{done['start'][11:16]}-{done['ts'][11:16]}", sent_after=came[11:16])


def test_power_cut_in_the_middle_of_a_slot(bench):
    accept(bench, plan(slots=[slot(m3=12.0, paid=True, minutes=90)]))
    bench.wait(lambda: any(t["active_booking"] == "B1" and t["budget_left_m3"] < 95 for t in bench.telemetry()), 40, "5 m3 pumped")
    before = 100 - bench.telemetry()[-1]["budget_left_m3"]
    minute = bench.telemetry()[-1]["ts"]
    bench.power_cut()
    bench.wait(lambda: bench.model.state == "switched_on", 10, "the drive stopping by itself")
    assert bench.model.fault is None, "SLL = per STT: no fault to reset"
    bench.power_on()
    assert bench.events("boot")[-1]["plan_version"] == 1, "plan read back from flash"
    time.sleep(1.5)
    assert bench.model.state != "operation_enabled", "no clock yet after the power cut"
    bench.set_clock(datetime.fromisoformat(minute) + timedelta(minutes=3))
    bench.wait(lambda: bench.count("slot_completed") == 1, 60, "slot_completed")
    ev = bench.events("slot_completed")[0]
    done = ev["m3"]
    assert done == pytest.approx(12.0, abs=0.6), "the farmer gets the rest of the booking, not a new one"
    assert ev["start"] < minute, "the receipt starts when the water first ran, before the power cut"
    record("When the board loses power in mid-slot the drive stops itself; the plan and the metered volume are read from flash and the farmer gets the rest",
           booked_m3=12.0, pumped_before_cut_m3=round(before, 2), total_m3=round(done, 2))


def test_back_to_back_slots_are_one_run_and_one_receipt(bench):
    slots = [slot(m3=14.0, paid=True, start=T0 + timedelta(minutes=15 * i), minutes=15) for i in range(3)]
    accept(bench, plan(slots=slots))
    bench.wait(lambda: bench.count("slot_completed") >= 1, 60, "slot_completed")
    time.sleep(simulated(3))
    done = bench.events("slot_completed")
    assert bench.count("slot_started") == 1 and len(done) == 1
    assert done[0]["m3"] == pytest.approx(14.0, abs=0.4)
    record("Slots of the same farmer that follow each other are one run and one receipt",
           slots=3, receipts=len(done), booked_m3=14.0, firmware_m3=round(done[0]["m3"], 2))


def test_factory_setting_would_have_tripped(bench):
    """Control: with the drive's factory SLL the same power cut ends in an SLF1 fault."""
    accept(bench, plan(slots=[slot(m3=12.0, paid=True, minutes=90)]))
    bench.wait(lambda: bench.model.state == "operation_enabled", 15, "running")
    bench.model.write(7010, 1)
    bench.power_cut()
    bench.wait(lambda: bench.model.fault == "SLF1", 10, "SLF1")
    record("Control: on the drive's factory setting the same power cut leaves an SLF1 fault", fault="SLF1")


def test_budget_cutoff(bench):
    accept(bench, plan(budget=5.0, slots=[slot(m3=50.0, paid=True)]))
    bench.wait(lambda: bench.count("budget_cutoff") == 1, 40, "budget_cutoff")
    bench.wait(lambda: bench.model.state != "operation_enabled", 10, "stopped")
    used = 5.0 - bench.telemetry()[-1]["budget_left_m3"]
    assert used <= 5.5
    record("The groundwater budget stops the pump even inside a paid slot", budget_m3=5.0, pumped_m3=round(used, 2))


def test_dry_well_and_drive_fault(bench):
    accept(bench, plan(slots=[slot(m3=50.0, paid=True, minutes=180)]))
    bench.wait(lambda: bench.model.state == "operation_enabled", 15, "running")
    bench.model.set_dry_run(True)
    bench.wait(lambda: bench.count("dry_run_cutoff") + bench.count("drive_fault") >= 1, 20, "cut-off")
    bench.wait(lambda: bench.model.state != "operation_enabled", 10, "stopped")
    record("A dry well stops the pump", event=(bench.events("dry_run_cutoff") + bench.events("drive_fault"))[0]["type"])


def test_day_plan_versions_and_payments(bench):
    day = [slot(b=f"BK-2024-12-10-{i:04d}", m3=9.5, start=T0.replace(hour=6) + timedelta(minutes=30 * i), minutes=30)
           for i in range(24)]
    full = plan(version=3, slots=day)
    size = len(json.dumps(full, separators=(",", ":")))
    accept(bench, full)
    code = unlock_code(SECRET.encode(), "P1", day[9]["booking_id"], 9.5, 0)
    bench.cmd(type="unlock", booking_id=day[9]["booking_id"], code=code)
    bench.wait(lambda: bench.count("unlocked") == 1, 10, "unlocked")
    bench.send("plan", plan(version=2, slots=[slot(b="OLD", paid=True)]))  # stale
    newer = plan(version=4, slots=[slot(b=day[9]["booking_id"], m3=6.0)])  # re-planned to 10:00, not marked paid
    accept(bench, newer)
    assert [e["version"] for e in bench.events("plan_accepted")] == [3, 4]
    bench.wait(lambda: bench.count("slot_started") == 1, 20, "payment kept across the re-plan")
    time.sleep(0.2)
    record("A full 24-slot day plan is accepted, an older version is ignored, and a payment survives a re-plan",
           plan_bytes=size)
