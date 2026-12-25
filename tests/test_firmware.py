"""The ESP32 firmware binary against the same rules as the Python edge.

Each test runs the compiled firmware in the ESP32 emulator, talking Modbus RTU to the Altivar simulator
(tests/firmware_bench.py). Skipped when the firmware is not built or the emulator is not installed.
`make firmware-evidence` runs them and writes reports/firmware.json.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from firmware_bench import BUILD, SCALE, SECRET, Bench, available, source_sha256
from sinchai_devices import altivar_map as M
from sinchai_devices.adapter import InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.changeover import Changeover, SimContactors
from sinchai_devices.commissioning import raw_values
from sinchai_devices.physics import PumpModel
from sinchai_edge.controller import EdgeController, MemoryUplink, unlock_code
from sinchai_edge.signing import sign_command, sign_plan

T0 = datetime(2024, 12, 10, 10, 0)
RESULTS: list[dict] = []
SEQUENCE = ["stop", "zero", "open", "select", "interlock", "close", "start", "running"]

why_not = available()
pytestmark = pytest.mark.skipif(why_not is not None, reason=why_not or "")


def slot(b="B1", m3=10.0, paid=False, start=T0, minutes=240, kind="water"):
    return {"start": start.isoformat(timespec="minutes"), "end": (start + timedelta(minutes=minutes)).isoformat(timespec="minutes"),
            "kind": kind, "booking_id": b, "m3": m3, "paid": paid}


def machine(kind, start=0, minutes=240):
    return slot(b=None, m3=0.0, start=T0 + timedelta(minutes=start), minutes=minutes, kind=kind)


def plan(version=1, budget=100.0, slots=None, **load_kwh):
    return {"pump_id": "P1", "version": version, "budget_remaining_m3": budget, "load_kwh": load_kwh, "slots": slots or [slot()]}


class PythonEdge:
    """The reference: the same plan on the Python edge."""

    def __init__(self, p: dict, pv: float = 4.0, contactors: bool = False):
        self.t, self.pv = T0, pv
        model = AltivarModel(pv_kw=lambda t: self.pv, clock=lambda: (self.t - T0).total_seconds())
        drive = InProcessAltivar(model)
        self.k = SimContactors()
        self.ec = EdgeController("P1", drive, SECRET.encode(), MemoryUplink(), stop_seen=True,
                                 output=Changeover(drive, self.k) if contactors else None)
        self.ec.receive_plan(json.loads(json.dumps(sign_plan(SECRET.encode(), p))))

    def run(self, minutes: float) -> PythonEdge:
        end = self.t + timedelta(minutes=minutes)
        while self.t < end:
            self.t += timedelta(seconds=1 if self.ec.switching else 10)
            self.ec.step(self.t)
            if self.ec.waiting_ready:
                self.ec.press_ready(self.t)
        return self

    def events(self, type_: str) -> list[dict]:
        return [{k: v for k, v in e.items() if k != "kind"} for e in self.ec.events if e.get("type") == type_]


@pytest.fixture
def bench():
    with Bench() as b:
        b.power_on()
        # somebody at the mill presses the ready button at once, and there is no water meter
        b.ask("provisioned", type="provision", secret=SECRET, helper=True, litres=0, stop_seen=True)
        b.set_clock(T0)
        yield b
        assert not b.crashes(), "the board started again by itself"


def accept(b: Bench, p: dict) -> None:
    n = b.count("plan_accepted")
    b.send("plan", sign_plan(SECRET.encode(), p))
    b.wait(lambda: b.count("plan_accepted") > n, 10, "plan_accepted")


def reset(b: Bench) -> None:
    n = b.count("acknowledged")
    b.reset()
    b.wait(lambda: b.count("acknowledged") > n, 10, "acknowledged")


def begin_day(b: Bench, p: dict) -> None:
    """The first plan, with the clock at its first slot however long the board needed to take it."""
    accept(b, p)
    b.set_clock(T0)


def simulated(minutes: float) -> float:
    return minutes * 60 / SCALE


def running(b: Bench) -> bool:
    return b.model.state == "operation_enabled"


def one_step(b: Bench, per_hour: float) -> float:
    """What a machine can still do before the board looks again; 12 s on an idle host."""
    return per_hour * b.step_h()


def check_contactors(b: Bench) -> None:
    """Replay what the board printed: a coil goes on only when nothing is closed, and two are never closed together."""
    closed: set[str] = set()
    coils: set[str] = set()
    for what, name, on in b.contactor_moves():
        group = coils if what == "coil" else closed
        if what == "coil" and on:
            assert not closed and not coils, f"coil {name} energised with {closed or coils} still in"
        group.add(name) if on else group.discard(name)
        assert len(closed) <= 1 and len(coils) <= 1
    assert all(sum(t["contactors"].values()) <= 1 for t in b.telemetry())


def record(rule: str, **numbers) -> None:
    RESULTS.append({"rule": rule, "passed": True, **numbers})


@pytest.fixture(scope="module", autouse=True)
def evidence(request):
    yield
    out = os.getenv("FIRMWARE_EVIDENCE")
    if out and RESULTS and not request.session.testsfailed:  # a run with a failed rule leaves the last complete one in place
        Path(out).write_text(json.dumps({
            "what": "ESP32 firmware binary run in the ESP32 emulator, Modbus RTU to the simulated Altivar drive",
            "not_shown": "No physical board, drive or contactor. The emulator has no radio, so messages use the serial port instead "
                         "of Wi-Fi. The contactors are simulated in the emulated build, and at 60x speed a changeover looks longer than it is.",
            "source_sha256": source_sha256(), "firmware_sha256": hashlib.sha256((BUILD / "firmware.bin").read_bytes()).hexdigest(),
            "firmware_bytes": (BUILD / "firmware.bin").stat().st_size, "time_scale": SCALE,
            "emulator_panics_before_the_firmware_ran": Bench.false_starts, "results": RESULTS}, indent=1) + "\n")


# ---------------------------------------------------------------- the bench itself
def alive(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (FileNotFoundError, ProcessLookupError):  # gone before the open, or between open and read
        return False


def test_no_emulator_is_left_behind():
    with Bench(image=b"\xff" * (4 * 1024 * 1024)) as b:  # an empty flash never boots
        pids = []
        real = b._must_run
        b._must_run = lambda t0, limit_s, what: (pids.append(b.proc.pid), real(t0, limit_s, what))
        with pytest.raises(AssertionError, match="boot"):
            b.power_on(limit_s=3)
        assert pids and not alive(pids[0]), "a failed boot"
    code = "import time\nfrom firmware_bench import Bench\nb = Bench()\nb.power_on()\nprint(b.proc.pid, flush=True)\ntime.sleep(600)\n"
    p = subprocess.Popen([sys.executable, "-c", code], cwd=Path(__file__).parent, stdout=subprocess.PIPE, text=True)
    try:
        pid = int(p.stdout.readline())
        assert alive(pid)
    finally:
        p.kill()
        p.wait()
        p.stdout.close()
    end = time.monotonic() + 10
    while alive(pid) and time.monotonic() < end:
        time.sleep(0.05)
    assert not alive(pid), "a killed test run"


# ---------------------------------------------------------------- water
def test_no_clock_no_pumping():
    with Bench() as b:
        b.power_on()
        b.ask("provisioned", type="provision", secret=SECRET)
        accept(b, plan(slots=[slot(paid=True)], battery=5.0))
        time.sleep(4)
        assert not running(b) and b.count("slot_started") == 0
        assert not b.contactor_moves(), "coils off at boot, and nothing switches without a clock"
        assert not b.crashes()
    record("With no clock the pump stays off")


def test_code_unlocks_once_and_stops_at_the_booked_volume(bench):
    p = plan(slots=[slot(m3=10.0)])
    begin_day(bench, p)
    time.sleep(simulated(3))
    assert not running(bench), "unpaid slot must not run"
    code = unlock_code(SECRET.encode(), "P1", "B1", 10.0)
    bench.ask("unlock_rejected", type="unlock", booking_id="B1", code="000000000")
    bench.ask("unlocked", type="unlock", booking_id="B1", code=code)
    bench.ask("unlock_rejected", type="unlock", booking_id="B1", code=code)
    assert bench.count("unlocked") == 1, "a code works once"
    bench.wait(lambda: bench.count("slot_completed") == 1, 60, "slot_completed")
    done = bench.events("slot_completed")[0]
    p["slots"][0]["paid"] = True
    py = PythonEdge(p).run(45).ec
    assert done["m3"] == pytest.approx(py.delivered_m3["B1"], abs=0.3 + one_step(bench, 30))
    bench.wait(lambda: not running(bench), 5, "stopped")
    record("An unpaid slot does not run; a code works once; the pump stops at the booked volume",
           booked_m3=10.0, firmware_m3=round(done["m3"], 2), python_edge_m3=round(py.delivered_m3["B1"], 2),
           firmware_kwh=round(done["kwh"], 2), python_edge_kwh=round(py.kwh_by_booking["B1"], 2))


def test_link_down_keeps_pumping_and_receipts_arrive_later(bench):
    begin_day(bench, plan(slots=[slot(m3=8.0, paid=True)]))
    bench.offline()
    n = len(bench.messages)
    bench.wait(lambda: running(bench), 15, "pump running offline")
    bench.wait(lambda: not running(bench), 45, "pump stopped offline")
    time.sleep(1)
    assert len(bench.messages) == n, "nothing leaves the board while the link is down"
    bench.online()
    bench.wait(lambda: bench.count("slot_completed") == 1, 10, "receipt after reconnect")
    kinds = [e["type"] for e in bench.events()]
    assert kinds.index("slot_started") < kinds.index("slot_completed")
    done = bench.events("slot_completed")[0]
    bench.wait(lambda: bench.telemetry()[-1]["ts"][:16] > done["ts"][:16], 15, "newer telemetry")
    came = bench.telemetry()[-1]["ts"]
    assert done["start"][:14] == "2024-12-10T10:" and done["start"] < done["ts"][:16] < came, "stamped when it happened, not when sent"
    record("With the link down the paid slot still runs, and its receipt is sent on reconnect with the time the water ran",
           booked_m3=8.0, firmware_m3=round(done["m3"], 2), ran=f"{done['start'][11:16]}-{done['ts'][11:16]}", sent_after=came[11:16])


def test_power_cut_in_the_middle_of_a_slot(bench):
    begin_day(bench, plan(slots=[slot(m3=12.0, paid=True)]))
    bench.wait(lambda: any(t["active_booking"] == "B1" and t["budget_left_m3"] < 95 for t in bench.telemetry()), 40, "5 m3 pumped")
    before = 100 - bench.telemetry()[-1]["budget_left_m3"]
    minute = bench.telemetry()[-1]["ts"]
    bench.power_cut()
    bench.wait(lambda: bench.model.state == "switched_on", 10, "the drive stopping by itself")
    assert bench.model.fault is None, "SLL = per STT: no fault to reset"
    bench.power_on()
    assert bench.events("boot")[-1]["plan_version"] == 1, "plan read back from flash"
    time.sleep(1.5)
    assert not running(bench), "no clock yet after the power cut"
    bench.set_clock(datetime.fromisoformat(minute) + timedelta(minutes=3))
    bench.wait(lambda: bench.count("slot_completed") == 1, 60, "slot_completed")
    ev = bench.events("slot_completed")[0]
    done = ev["m3"]
    assert done == pytest.approx(12.0, abs=0.5 + one_step(bench, 30)), "the farmer gets the rest of the booking, not a new one"
    assert ev["start"] < minute, "the receipt starts when the water first ran, before the power cut"
    record("When the board loses power in mid-slot the drive stops itself; the plan and the metered volume are read from flash and the farmer gets the rest",
           booked_m3=12.0, pumped_before_cut_m3=round(before, 2), total_m3=round(done, 2))


def test_back_to_back_slots_are_one_run_and_one_receipt(bench):
    slots = [slot(m3=14.0, paid=True, start=T0 + timedelta(minutes=20 * i), minutes=20) for i in range(3)]
    begin_day(bench, plan(slots=slots))
    bench.wait(lambda: bench.count("slot_completed") >= 1, 60, "slot_completed")
    time.sleep(simulated(3))
    done = bench.events("slot_completed")
    assert bench.count("slot_started") == 1 and len(done) == 1
    assert done[0]["m3"] == pytest.approx(14.0, abs=0.3 + one_step(bench, 30))
    record("Slots of the same farmer that follow each other are one run and one receipt",
           slots=3, receipts=len(done), booked_m3=14.0, firmware_m3=round(done[0]["m3"], 2))


def test_factory_setting_would_have_tripped(bench):
    """Control: with the drive's factory SLL the same power cut ends in an SLF1 fault."""
    begin_day(bench, plan(slots=[slot(m3=12.0, paid=True)]))
    bench.wait(lambda: running(bench), 15, "running")
    bench.model.write(7010, 1)
    bench.power_cut()
    bench.wait(lambda: bench.model.fault == "SLF1", 10, "SLF1")
    record("Control: on the drive's factory setting the same power cut leaves an SLF1 fault", fault="SLF1")


def test_budget_cutoff(bench):
    begin_day(bench, plan(budget=5.0, slots=[slot(m3=50.0, paid=True)]))
    bench.wait(lambda: bench.count("budget_cutoff") == 1, 40, "budget_cutoff")
    bench.wait(lambda: not running(bench), 10, "stopped")
    used = 5.0 - bench.telemetry()[-1]["budget_left_m3"]
    assert used <= 5.4 + one_step(bench, 30)
    record("The groundwater limit stops the pump even inside a paid slot", budget_m3=5.0, pumped_m3=round(used, 2))


def test_water_without_a_receipt_stays_on_the_limit_when_a_new_plan_comes(bench):
    """The platform takes receipts off the limit. What the pump gave since the last one it learns only later."""
    p = plan(budget=20.0, slots=[slot(m3=50.0, paid=True)])
    begin_day(bench, p)
    bench.wait(lambda: any(t["active_booking"] == "B1" and t["budget_left_m3"] < 12 for t in bench.telemetry()), 60, "8 m3 pumped")
    accept(bench, {**p, "version": 2})
    n = len(bench.telemetry())
    bench.wait(lambda: len(bench.telemetry()) > n + 1, 10, "a reading under the new plan")
    left = bench.telemetry()[n + 1]["budget_left_m3"]
    assert left < 12, "a new plan does not give the same water a second time"
    bench.wait(lambda: bench.count("budget_cutoff") == 1, 60, "budget_cutoff")
    bench.wait(lambda: bench.count("slot_completed") == 1, 10, "the receipt")
    given = bench.events("slot_completed")[0]["m3"]
    assert given == pytest.approx(20.0, abs=0.5 + one_step(bench, 30))
    accept(bench, {**p, "version": 3, "budget_remaining_m3": 9.0, "slots": [machine("idle")]})
    n = len(bench.telemetry())
    bench.wait(lambda: len(bench.telemetry()) > n + 1, 10, "a reading under the third plan")
    assert bench.telemetry()[-1]["budget_left_m3"] == pytest.approx(9.0, abs=0.01), "that water has its receipt, so the platform has counted it"
    record("A new plan in the middle of a run does not give the same groundwater twice: water without a receipt stays on the limit", budget_m3=20.0, pumped_m3=round(given, 2))


def test_another_pumps_plate_is_a_setting():
    """The same motor at twice the depth gives half the water. With the curve of the usual pump the farmer would pay for twice as much."""
    deep = PumpModel(rated_kw=3.7, q_rated_m3h=15.0, h_rated_m=40.0)
    with Bench(pump=deep) as b:
        b.power_on()
        b.ask("provisioned", type="provision", secret=SECRET, litres=0, stop_seen=True, pumpKw=3.7, pumpM3h=15.0, pumpM=40.0)
        b.power_cut()
        b.power_on()
        b.set_clock(T0)
        begin_day(b, plan(slots=[slot(m3=6.0, paid=True)]))
        b.wait(lambda: b.count("slot_completed") == 1, 90, "slot_completed")
        done = b.events("slot_completed")[0]
        assert done["method"] == "drive-estimate" and done["m3"] == pytest.approx(6.0, abs=0.3 + one_step(b, 15))
        assert done["m3"] == pytest.approx(b.model.water_m3, abs=0.4 + one_step(b, 15)), "what is billed is what came"
        assert b.count("dry_run_cutoff") == 0 and not b.crashes()
        # A plate that cannot be is a slip of the finger: the board goes on with the usual pump.
        b.ask("provisioned", type="provision", secret=SECRET, litres=0, stop_seen=True, pumpM3h=0.0)
        b.power_cut()
        b.power_on()
        assert not b.crashes()
        record("The plate of this site's pump is a setting: without a water meter a deep pump is billed by its own curve",
               plate="3.7 kW, 15 m3/h at 40 m", billed_m3=done["m3"], pumped_m3=round(b.model.water_m3, 2))


def test_dry_well_and_drive_fault(bench):
    begin_day(bench, plan(slots=[slot(m3=50.0, paid=True)]))
    bench.wait(lambda: running(bench), 15, "running")
    bench.model.set_dry_run(True)
    bench.wait(lambda: bench.count("dry_run_cutoff") + bench.count("drive_fault") >= 1, 20, "cut-off")
    bench.wait(lambda: not running(bench), 10, "stopped")
    record("A dry well stops the pump", event=(bench.events("dry_run_cutoff") + bench.events("drive_fault"))[0]["type"])


def test_day_plan_versions_and_payments(bench):
    day = [slot(b=f"BK-2024-12-10-{i:04d}", m3=9.5, start=T0.replace(hour=6) + timedelta(minutes=30 * i), minutes=30)
           for i in range(24)]
    full = plan(version=3, slots=day)
    size = len(json.dumps(full, separators=(",", ":")))
    accept(bench, full)
    code = unlock_code(SECRET.encode(), "P1", day[9]["booking_id"], 9.5)
    bench.cmd(type="unlock", booking_id=day[9]["booking_id"], code=code)
    bench.wait(lambda: bench.count("unlocked") == 1, 10, "unlocked")
    bench.send("plan", sign_plan(SECRET.encode(), plan(version=2, slots=[slot(b="OLD", paid=True)])))  # stale
    bench.wait(lambda: bench.count("plan_refused") == 1, 10, "the stale plan refused")
    bench.send("plan", sign_plan(SECRET.encode(), full))  # the broker sends its last plan again on every connection
    newer = plan(version=4, slots=[slot(b=day[9]["booking_id"], m3=6.0)])  # re-planned to 10:00, not marked paid
    accept(bench, newer)
    assert [e["version"] for e in bench.events("plan_accepted")] == [3, 4]
    bench.wait(lambda: bench.count("slot_started") == 1, 20, "payment kept across the re-plan")
    time.sleep(0.2)
    record("A full 24-slot day plan is accepted, an older version is ignored, and a payment survives a re-plan",
           plan_bytes=size)


# ---------------------------------------------------------------- one drive, three machines
def test_water_mill_and_chaff_share_the_drive_and_the_energy_adds_up(bench):
    m = round(30 * min(bench.slow(), 3))  # minutes; a slow host needs more of them for a changeover
    p = plan(slots=[slot(m3=500.0, paid=True, minutes=m), machine("mill", m, m), machine("chaff", 2 * m, m)],
             budget=900.0, mill=20.0, chaff=20.0)
    bench.pv_kw = 4.4
    begin_day(bench, p)
    bench.wait(lambda: bench.count("load_completed") == 2, 130, "mill and chaff cutter done")
    time.sleep(simulated(3))

    # the order of the steps, as the board printed them
    runs = bench.steps()
    assert [[s for s, _ in r] for r in runs] == [SEQUENCE] * 3
    for config, r in enumerate(runs):
        said = dict(r)
        assert said["open"].startswith("RFR = 0.0 Hz") and said["select"].endswith(f"configuration {config}")
        assert said["interlock"].startswith(f"CNFS = {config + 1}")
        assert said["close"] == f"all open; closing K{config + 1}" and said["start"].startswith(f"K{config + 1} closed; run command")
    check_contactors(bench)
    assert [name for what, name, on in bench.contactor_moves() if what == "contact" and on] == ["K1", "K2", "K3"]
    switches = [(e["from"], e["to"]) for e in bench.events("changeover")]
    assert switches == [(None, "pump"), ("pump", "mill"), ("mill", "chaff")]

    # the same from the drive's side: it is asked to run from standstill, and every command keeps the configuration bits
    words = bench.commands
    assert [w & 0xF000 for w, hz in words if w & 0x0F == 0x0F] == [0, 1 << 12, 1 << 13]
    assert all(hz == 0.0 for w, hz in words if w & 0x0F == 0x0F)
    bits = [w & 0xF000 for w, _ in words]
    assert bits == sorted(bits), "the bits of a motor stay until the next one is chosen"
    assert [w for w, hz in words if w & 0x0F == 0x07 and hz > 40] == [0x0007, 0x1007, 0x2007], "also when it is stopped"

    # one total for each machine, and together they explain the drive's own counter
    water, = bench.events("slot_completed")
    loads = {e["load"]: e for e in bench.events("load_completed")}
    assert set(loads) == {"mill", "chaff"} and bench.count("load_completed") == 2
    got = [water["kwh"], loads["mill"]["kwh"], loads["chaff"]["kwh"]]
    assert sum(got) == pytest.approx(bench.model.energy_wh / 1000, rel=0.03)
    assert got == [pytest.approx(x, rel=0.03) for x in bench.kwh]
    assert min(got) > 0.5

    py = PythonEdge(p, pv=4.4, contactors=True).run(3 * m + 1)
    for kind in ("slot_started", "load_completed", "changeover"):
        assert set(bench.events(kind)[-1]) == set(py.events(kind)[-1]), f"{kind} has the fields of the Python edge"
    record("Water, flour mill and chaff cutter share one drive in one day: 0 Hz, open, check, select, check, close, check, start. Never two contactors closed, and one total for each machine",
           changeovers=[f"{a or 'nothing'} to {b}" for a, b in switches],
           firmware_kwh={"water": got[0], "mill": got[1], "chaff": got[2]}, drive_kwh=[round(x, 3) for x in bench.kwh],
           difference_pct=round(100 * (sum(got) / (bench.model.energy_wh / 1000) - 1), 2))


def test_a_contactor_opens_only_when_no_current_flows(bench, monkeypatch):
    """A drive with its factory setting sends current through the standing motor for half a second. Here for longer, so that the board has time to see it."""
    monkeypatch.setattr("sinchai_devices.altivar_model.INJECT_S", 15.0)
    begin_day(bench, plan(slots=[slot("B1", 60.0, True, minutes=30), machine("mill", start=30)], mill=8.0))
    bench.wait(lambda: running(bench), 20, "the pump")
    bench.model.set_by_hand("ADC", 1, 0)
    amps: list[float] = []
    advance = bench.model._advance

    def watch(now: float, dt: float) -> None:
        advance(now, dt)
        if "K1" in bench.closed() and bench.model.freq_hz == 0:
            amps.append(bench.model.regs[M.addr("LCR")] / 10)
    bench.model._advance = watch
    bench.wait(lambda: bench.count("changeover") == 2, 60, "the mill")
    opened = next(x for x in bench.log if "RFR = 0.0 Hz" in x and "opening K1" in x)
    assert max(amps) > 6 and "0.0 A" in opened and bench.events("changeover")[1]["seconds"] > 15
    check_contactors(bench)
    record("A contactor opens only when the motor stands and the drive sends no current, so not during the braking current that the drive gives from the factory",
           amps_at_standstill=max(amps))


def test_unpaid_water_goes_to_the_mill_until_the_farmer_pays(bench):
    begin_day(bench, plan(slots=[slot(m3=6.0)], mill=8.0))
    bench.wait(lambda: any(t["load"] == "mill" and t["power_kw"] > 3 for t in bench.telemetry()), 20, "mill on unpaid water")
    assert bench.telemetry()[-1]["budget_left_m3"] == 100, "no water"
    time.sleep(simulated(5))
    bench.ask("unlocked", type="unlock", booking_id="B1", code=unlock_code(SECRET.encode(), "P1", "B1", 6.0))
    bench.wait(lambda: bench.count("slot_completed") == 1, 40, "the farmer's water")
    order = [(e["type"], e.get("load")) for e in bench.events() if e["type"] in ("slot_started", "load_completed", "slot_completed")]
    assert order == [("slot_started", "mill"), ("load_completed", "mill"), ("slot_started", "water"), ("slot_completed", None)]
    ground, water = bench.events("load_completed")[0], bench.events("slot_completed")[0]
    assert water["m3"] == pytest.approx(6.0, abs=0.3 + one_step(bench, 30))
    check_contactors(bench)
    record("A water slot nobody has paid for gives its sun to the mill; when the farmer enters the code the pump takes over",
           mill_kwh=ground["kwh"], water_m3=water["m3"])


def test_mill_stops_at_its_daily_energy_offline_and_in_weak_sun(bench):
    begin_day(bench, plan(slots=[machine("mill")], mill=1.0))
    bench.offline()
    bench.wait(lambda: running(bench), 20, "mill running offline")
    bench.wait(lambda: not running(bench), 60, "mill stopped offline")
    bench.online()
    bench.wait(lambda: bench.count("load_completed") == 1, 10, "the total after reconnect")
    first = bench.events("load_completed")[0]
    assert 0.98 <= first["kwh"] <= 1.02 + one_step(bench, 3.7)
    bench.wait(lambda: bench.telemetry()[-1]["ts"] > first["ts"], 15, "newer telemetry")
    assert first["day"] == "2024-12-10" and first["start"] < first["ts"][:16], "stamped when it happened, not when sent"
    kinds = [e["type"] for e in bench.events()]
    assert kinds.index("slot_started") < kinds.index("changeover") < kinds.index("load_completed")

    accept(bench, plan(version=2, slots=[machine("mill")], mill=8.0))  # more for the day, but clouds come
    bench.wait(lambda: running(bench), 20, "mill running again")
    time.sleep(simulated(5))
    assert running(bench) and bench.count("mill_low_sun") == 0
    bench.pv_kw = 1.2
    bench.wait(lambda: bench.count("load_completed") == 2, 30, "stopped in weak sun")
    low, second = bench.events("mill_low_sun")[0], bench.events("load_completed")[1]
    assert low["power_kw"] < 2.0 and second["kwh"] > first["kwh"], "the total of the day goes on"
    bench.pv_kw = 4.0
    time.sleep(simulated(4))
    assert not running(bench) and bench.count("load_completed") == 2, "off for the rest of the slot"

    py = PythonEdge(plan(slots=[machine("mill")], mill=8.0), pv=1.2, contactors=True).run(20)
    assert set(low) == set(py.events("mill_low_sun")[0])
    record("The mill stops at its energy for the day, also with the link down, and for the rest of its slot when the sun is too weak to grind",
           cap_kwh=1.0, firmware_kwh=first["kwh"], weak_sun_kw=low["power_kw"], day_total_kwh=second["kwh"])


def test_power_cut_while_the_mill_runs(bench):
    begin_day(bench, plan(slots=[machine("mill")], mill=2.0))
    bench.wait(lambda: bench.kwh[1] > 0.8, 40, "0.8 kWh ground")
    minute = bench.telemetry()[-1]["ts"]
    bench.power_cut()
    before, seen = bench.kwh[1], len(bench.contactor_moves())
    bench.wait(lambda: bench.model.state == "switched_on", 10, "the drive stopping by itself")
    unseen = bench.kwh[1] - before  # the drive waits 5 real seconds, which is 5 minutes here; no board was there to count
    bench.power_on()
    time.sleep(1)
    assert len(bench.contactor_moves()) == seen, "every coil is off after a power cut"
    bench.set_clock(datetime.fromisoformat(minute) + timedelta(minutes=3))
    bench.wait(lambda: bench.count("load_completed") == 1, 60, "load_completed")
    done, = bench.events("load_completed")
    assert done["start"] < minute and done["kwh"] == pytest.approx(2.0, abs=0.02 + one_step(bench, 3.7))
    assert bench.kwh[1] - unseen == pytest.approx(2.0, abs=0.1 + 2 * one_step(bench, 3.7)), "the mill gets the rest, not a new allowance"
    assert bench.events("changeover")[-1]["from"] is None and bench.events("changeover")[-1]["to"] == "mill"
    record("After a power cut the limits and the day's energy are read from flash, all contactors are open, and the mill gets only the rest",
           cap_kwh=2.0, before_cut_kwh=round(before, 2), firmware_kwh=done["kwh"], drive_kwh=round(bench.kwh[1] - unseen, 2))


def test_stuck_contactor_stops_everything_until_someone_looks(bench):
    caps = {"budget": 500.0, "mill": 20.0, "chaff": 20.0}
    begin_day(bench, plan(slots=[slot(m3=500.0, paid=True)], **caps))
    bench.wait(lambda: bench.count("changeover") == 1, 20, "pump running")
    bench.ask("contactor_set", type="contactor", stuck_closed="K1")
    accept(bench, plan(version=2, slots=[machine("mill")], **caps))
    bench.wait(lambda: bench.count("changeover_failed") == 1, 40, "changeover_failed")
    failed = bench.events("changeover_failed")[0]
    assert failed["why"] == "K1 stuck closed: changeover stopped, all coils off"
    assert [s for s, _ in bench.steps()[-1]] == ["stop", "zero", "open", "failed"]
    assert bench.closed() == {"K1"} and bench.contactor_moves()[-1] == ("coil", "K1", False)
    moves, asked = len(bench.contactor_moves()), len(bench.commands)
    time.sleep(simulated(4))
    assert not running(bench) and len(bench.contactor_moves()) == moves, "nothing is switched any more"
    assert all(w & 0x0F != 0x0F for w, _ in bench.commands[asked:]), "and nothing is started"

    reset(bench)  # reset, but the contactor still sticks
    bench.wait(lambda: bench.count("changeover_failed") == 2, 20, "the same failure again")
    assert len(bench.contactor_moves()) == moves and not running(bench)

    bench.ask("contactor_set", type="contactor")  # freed by the operator, then acknowledged
    reset(bench)
    bench.wait(lambda: bench.telemetry()[-1]["load"] == "mill", 20, "mill running")
    assert bench.closed() == {"K2"} and bench.events("acknowledged")[-1]["fault"] == "changeover"

    bench.ask("contactor_set", type="contactor", fails_to_close="K3")
    accept(bench, plan(version=3, slots=[machine("chaff")], **caps))
    bench.wait(lambda: bench.count("changeover_failed") == 3, 20, "K3 does not close")
    assert bench.events("changeover_failed")[-1]["why"] == "K3 did not close within 0.15 s: all coils off"
    bench.wait(lambda: not running(bench), 5, "stopped")
    assert not bench.closed() and bench.contactor_moves()[-1] == ("coil", "K3", False)
    check_contactors(bench)

    py = PythonEdge(plan(slots=[slot(m3=100.0, paid=True, minutes=12), machine("mill", 12)], mill=8.0), contactors=True).run(8)
    py.k.stuck_closed = "K1"
    py.run(10)
    py.ec.acknowledge(py.t)
    assert py.events("changeover_failed")[0]["why"] == failed["why"]
    for kind in ("changeover_failed", "acknowledged"):
        assert set(bench.events(kind)[0]) == set(py.events(kind)[0])
    record("A contactor that sticks or does not close stops everything with all coils off; nothing starts until someone resets it",
           stuck=failed["why"], not_closing=bench.events("changeover_failed")[-1]["why"])


def test_a_trip_is_kept_through_a_power_cut(bench):
    """Whatever stopped it looks healthy when the power is back: the contactor is free, the earth fault has dried up, the drive has
    forgotten its fault. Still nobody has looked."""
    caps = {"budget": 500.0, "mill": 20.0}
    pump, mill = plan(slots=[slot(m3=500.0, paid=True, minutes=900)], **caps), plan(slots=[machine("mill", minutes=900)], **caps)
    version, kept = 1, {}

    def trips(what: str, reasons: tuple[str, ...], cause) -> None:
        nonlocal version
        accept(bench, {**pump, "version": version})
        bench.set_clock(T0 + timedelta(hours=version))
        bench.wait(lambda: running(bench) and bench.telemetry()[-1]["load"] == "water", 40, "pumping")
        version += 1
        cause()
        bench.wait(lambda: bench.telemetry()[-1]["tripped"] in reasons, 40, what)
        reason = bench.telemetry()[-1]["tripped"]
        bench.power_cut()
        bench.model.set_dry_run(False)
        bench.model.fault, bench.model.state = None, "switch_on_disabled"  # the drive had no power either
        seen, asked = len(bench.contactor_moves()), len(bench.commands)
        bench.power_on()
        bench.set_clock(T0 + timedelta(hours=version))
        time.sleep(simulated(6))
        tel = bench.telemetry()[-1]
        assert not running(bench) and bench.model.freq_hz == 0 and tel["tripped"] == reason and tel["load"] is None, what
        assert len(bench.contactor_moves()) == seen and all(w & 0x0F != 0x0F for w, _ in bench.commands[asked:]), what
        reset(bench)
        assert bench.events("acknowledged")[-1]["fault"] == reason
        bench.wait(lambda: running(bench), 40, "running after the reset")
        kept[what] = reason

    def stuck() -> None:
        nonlocal version
        bench.ask("contactor_set", type="contactor", stuck_closed="K1")
        accept(bench, {**mill, "version": version})
        version += 1

    trips("a contactor that stuck once", ("changeover",), stuck)
    trips("a contactor that opened under a running motor", ("changeover",),
          lambda: bench.ask("contactor_set", type="contactor", fails_to_close="K1"))
    assert bench.events("changeover_failed")[-1]["why"] == "K1 opened while its motor ran: all coils off"
    trips("an earth fault that dried up", ("drive_fault",), lambda: bench.model.inject_fault("EPF1"))
    assert bench.events("drive_fault")[-1]["lft"] == 8
    trips("a dry well", ("dry_run", "drive_fault"), lambda: bench.model.set_dry_run(True))  # whichever sees it first
    check_contactors(bench)
    record("After a power cut nothing starts until somebody resets what had stopped it, also when the cause cannot be seen any more", kept=kept)


def test_a_drive_that_is_not_set_up_starts_nothing():
    """A drive as it leaves the factory does not take commands over Modbus. The board names one setting after the other until all of
    them are right, for the pump and then for the mill."""
    with Bench(factory=True) as b:
        b.power_on()
        b.ask("provisioned", type="provision", secret=SECRET, helper=True, litres=0, stop_seen=True)
        b.set_clock(T0)
        b.model.write(8501, 6), b.model.write(8501, 15)
        assert not running(b), "it does not listen"
        begin_day(b, plan(slots=[slot(m3=500.0, paid=True, minutes=600)], budget=900.0, mill=20.0))
        named = []
        for motor, config, version in (("pump", 0, 1), ("mill", 1, 2)):
            if version > 1:
                accept(b, plan(version=version, slots=[machine("mill", minutes=600)], budget=900.0, mill=20.0))
            right = raw_values(motor)
            while True:
                n = b.count("drive_not_set_up")
                b.wait(lambda n=n, load=("water", "mill")[config]: b.count("drive_not_set_up") > n or (
                    running(b) and b.telemetry()[-1]["load"] == load), 60, "a named setting or a running motor")
                if b.count("drive_not_set_up") == n:
                    break
                said = b.events("drive_not_set_up")[-1]
                assert not running(b) and not b.closed() and said["reads"] == b.model.regs[M.addr(said["setting"])]
                b.wait(lambda: b.telemetry()[-1]["tripped"] == "drive_setup", 10, "drive_setup")
                named.append((said["load"], said["setting"]))
                b.model.set_by_hand(said["setting"], right[said["setting"]], None if said["setting"] in ("CHM", "CNF1", "CNF2") else config)
                reset(b)
        assert named == [("water", s) for s in ("CHM", "CNF1", "CNF2", "CHCF", "FR1", "RFC", "OPL", "ETF", "LET", "ADC", "ACC", "DEC", "LSP", "ULT")] + [
            ("mill", s) for s in ("CHCF", "FR1", "RFC", "OPL", "ETF", "LET", "ADC", "CTT")]
        assert not b.crashes()
        py = PythonEdge(plan(slots=[slot(paid=True)]), contactors=True)
        py.ec.drive.model.set_by_hand("CHCF", 2)
        py.run(3)
        assert set(b.events("drive_not_set_up")[0]) == set(py.events("drive_not_set_up")[0])
        record("On a drive that is not set up nothing starts, and the board names the setting that is wrong: from the factory settings one after "
               "the other, for each motor, until all are right", named=len(named))


def test_too_little_sun_for_the_drive_is_not_a_fault(bench):
    begin_day(bench, plan(slots=[slot(m3=500.0, paid=True, minutes=30), machine("mill", 30)], budget=900.0, mill=20.0))
    bench.wait(lambda: running(bench) and bench.telemetry()[-1]["load"] == "water", 30, "pumping")
    bench.model.set_no_sun(True)
    bench.wait(lambda: bench.count("slot_completed") == 1, 10, "the receipt")
    time.sleep(simulated(3))
    assert bench.count("drive_fault") == bench.count("restart") == 0 and bench.telemetry()[-1]["tripped"] is None
    bench.power_cut()
    bench.model.set_no_sun(False)
    bench.power_on()
    bench.set_clock(T0 + timedelta(minutes=10))
    bench.wait(lambda: running(bench), 40, "pumping the next morning, and nobody had to come")
    bench.set_clock(T0 + timedelta(minutes=31))
    bench.wait(lambda: running(bench) and bench.telemetry()[-1]["load"] == "mill", 60, "the mill")
    bench.model.set_no_sun(True)
    bench.wait(lambda: bench.count("stopped") == 1, 10, "held")
    bench.model.set_no_sun(False)
    time.sleep(simulated(3))
    assert not running(bench) and bench.events("stopped")[0]["by"] == "machine", "somebody may have a hand in the mill"
    record("When the panels give too little for the drive itself (USF, every evening) the pump goes on by itself when the sun is back; a mill waits for a person",
           drive_fault_events=0)


def test_a_pump_that_turns_too_slowly_for_its_motor_rests(bench):
    bench.model.pump = PumpModel(rated_kw=3.7, q_rated_m3h=30, h_rated_m=20, static_head_ratio=0.2)  # water comes from 19 Hz up
    bench.pv_kw = 0.5
    p = plan(slots=[slot(m3=12.0, paid=True, minutes=600)])
    begin_day(bench, p)
    bench.wait(lambda: bench.count("pump_low_sun") == 2, 60, "two starts in weak sun")
    first, second = bench.events("pump_low_sun")
    assert 0 < first["freq_hz"] < 30 and first["booking_id"] == "B1"
    apart = datetime.fromisoformat(second["ts"]) - datetime.fromisoformat(first["ts"])
    assert timedelta(minutes=12) <= apart <= timedelta(minutes=14 + 4 * bench.slow()), "not started every minute"
    bench.pv_kw = 4.4
    bench.wait(lambda: running(bench) and bench.model.freq_hz > 49, 60, "the sun is back")
    bench.wait(lambda: any(e["m3"] > 11 for e in bench.events("slot_completed")), 60, "the whole booking")
    assert bench.count("pump_low_sun") == 2 and bench.count("stopped") == 0 and bench.telemetry()[-1]["tripped"] is None
    totals = [e["m3"] for e in bench.events("slot_completed")]
    assert totals == sorted(totals) and totals[-1] == pytest.approx(12.0, abs=0.3 + one_step(bench, 30))

    py = PythonEdge(p, pv=0.5)
    py.ec.drive.model.pump = bench.model.pump
    assert set(first) == set(py.run(20).events("pump_low_sun")[0])
    record("A pump that turns below 30 Hz for 3 minutes, which its motor's bearing does not stand, rests for 10 minutes and is tried again; the booking keeps "
           "its right to all of its water", weak_sun_hz=first["freq_hz"], minutes_between_starts=round(apart.total_seconds() / 60), booked_m3=12.0, firmware_m3=round(totals[-1], 2))


def test_each_run_of_a_booking_keeps_its_own_times_through_a_power_cut(bench):
    slots = [slot(m3=500.0, paid=True, minutes=60), slot("B2", 500.0, True, T0 + timedelta(minutes=60), 60),
             slot(m3=500.0, paid=True, start=T0 + timedelta(minutes=120), minutes=30)]
    begin_day(bench, plan(slots=slots, budget=2000.0))
    bench.offline()
    time.sleep(simulated(8))
    bench.power_cut()
    ran = bench.model.water_m3
    bench.model.state = "switch_on_disabled"
    bench.power_on()  # which also puts the link up again
    bench.set_clock(T0 + timedelta(minutes=118))
    receipts = lambda: [e for e in bench.events("slot_completed") if e["booking_id"] == "B1"]  # noqa: E731
    bench.wait(lambda: len(receipts()) == 2, 120, "a receipt for each run")
    first, second = receipts()
    assert "10:00" <= first["start"][11:16] < first["ts"][11:16] <= "10:30", "it ends when it was last seen running"
    assert second["start"][11:16] >= "12:00" and second["ts"][11:16] >= "12:30"
    assert first["m3"] == pytest.approx(ran, abs=1.0 + one_step(bench, 30))
    hours = (datetime.fromisoformat(second["ts"][:16]) - datetime.fromisoformat(second["start"][:16])).total_seconds() / 3600
    assert 1 < second["m3"] - first["m3"] <= 31 * hours + 1, "only its own water"
    record("A run that a power cut ends gets its own receipt, up to the minute it was last seen running, so the next run of the booking carries only its own water",
           first_run_m3=first["m3"], total_m3=second["m3"])


def test_a_drive_that_does_not_run_is_tried_again(bench):
    bench.deaf = True
    begin_day(bench, plan(slots=[slot(m3=5.0, paid=True)]))
    bench.wait(lambda: bench.count("start_failed") >= 2, 40, "two failed starts")
    assert bench.count("slot_started") == 0
    bench.deaf = False
    bench.wait(lambda: bench.count("slot_started") == 1, 20, "started in the end")
    bench.wait(lambda: bench.telemetry()[-1]["freq_hz"] >= 45, 10, "at speed")
    time.sleep(simulated(1))
    bench.model.state = "switched_on"  # the drive stops by itself
    bench.wait(lambda: bench.count("restart") == 1, 10, "restart")
    bench.wait(lambda: bench.count("slot_completed") == 1, 40, "the booking is finished")
    assert bench.events("restart")[0]["state"] == "switched_on" and bench.count("slot_started") == 1
    assert bench.events("slot_completed")[0]["m3"] == pytest.approx(5.0, abs=0.3 + one_step(bench, 30))

    py = PythonEdge(plan(slots=[slot(m3=5.0, paid=True)]))
    real = py.ec.drive.start
    py.ec.drive.start = lambda hz: (_ for _ in ()).throw(TimeoutError("no reply"))
    py.run(1)
    py.ec.drive.start = real
    py.run(1)
    py.ec.drive.stop()
    py.run(1)
    for kind in ("start_failed", "restart"):
        assert set(bench.events(kind)[0]) == set(py.events(kind)[0])
    record("A pump that does not start, or stops by itself, is started again every 30 seconds",
           failed_starts=bench.count("start_failed"), restarts=1)


def test_a_board_that_no_longer_hears_the_drive_is_silent(bench):
    begin_day(bench, plan(slots=[slot(m3=500.0, paid=True, minutes=600)], budget=900.0))
    # some readings of the running pump, so that the start is over: a start that gets no answer sends a stop of its own
    bench.wait(lambda: all(t["load"] == "water" and t["freq_hz"] > 40 for t in bench.telemetry()[-3:]), 30, "pumping")
    asked, commands, cut = len(bench.asked), len(bench.commands), time.monotonic()
    bench.mute = True
    bench.wait(lambda: not running(bench), 30, "the drive stopped by its own timer or by the last stop")
    stopped_after = time.monotonic() - cut
    bench.wait(lambda: bench.count("drive_silent") == 1 and not bench.closed(), 40, "the contactor opening")
    opened_after = time.monotonic() - cut
    assert bench.model.freq_hz == 0 and bench.model.fault is None and bench.count("slot_completed") == 1
    assert sum(w & 0x0F == 0x07 for w, _ in bench.commands[commands:]) == 1, "one last stop"
    bench.wait(lambda: bench.asked[-1] - bench.asked[-2] > 25, 40, "one question now and then")
    assert stopped_after < 10 + 5 + 2 * bench.slow() + 4 and opened_after > 25 and len(bench.asked) > asked
    assert bench.telemetry()[-1]["drive_ok"] is False and not running(bench)

    bench.model.write(7010, 1)  # the drive lost its power in the meantime and has its factory setting again
    bench.mute = False
    bench.wait(lambda: bench.count("drive_answers") == 1, 40, "the drive answers again")
    bench.wait(lambda: running(bench), 30, "pumping again")
    assert bench.model.regs[7010] == 2, "commissioned again before the pump starts"
    assert bench.events("changeover")[-1]["from"] is None, "and all contactors were checked again"
    record("A board that no longer hears the drive sends one stop and is silent, so that the drive stops itself; it goes on only from a stopped drive",
           stopped_after_s=round(stopped_after, 1), contactor_open_after_s=round(opened_after, 1))


def test_a_stop_command_holds(bench):
    begin_day(bench, plan(slots=[slot(m3=6.0, paid=True)], mill=8.0))
    bench.wait(lambda: any(t["active_booking"] == "B1" and t["budget_left_m3"] < 98 for t in bench.telemetry()), 30, "2 m3 pumped")
    bench.cmd(type="stop")
    bench.wait(lambda: bench.count("slot_completed") == 1, 10, "receipt for the water so far")
    bench.cmd(type="stop")  # a message can arrive twice
    time.sleep(simulated(3))
    assert not running(bench) and bench.count("restart") == 0, "stopped means stopped"
    accept(bench, plan(version=2, slots=[slot("B2", m3=3.0, paid=True)], mill=8.0))
    time.sleep(simulated(3))
    assert not running(bench) and bench.count("stopped") == 1, "not for the next farmer either: somebody may have a hand in it"
    accept(bench, plan(version=3, slots=[slot(m3=6.0, paid=True)], mill=8.0))
    bench.reset()
    bench.wait(lambda: bench.count("slot_completed") == 2, 40, "the rest of the booking")
    assert bench.events("slot_completed")[1]["m3"] == pytest.approx(6.0, abs=0.3 + one_step(bench, 30))

    accept(bench, plan(version=4, slots=[machine("mill")], mill=8.0))
    bench.wait(lambda: len(bench.steps()) == 2 and len(bench.steps()[1]) >= 2, 40, "changeover to the mill")
    bench.cmd(type="stop")
    bench.wait(lambda: bench.count("changeover") == 2, 20, "end of the changeover")
    time.sleep(simulated(3))
    assert bench.steps()[1][-1][0] == "off" and not running(bench), "a stop during a changeover does not end in a running mill"
    assert bench.kwh[1] < 0.05
    bench.power_cut()
    bench.power_on()
    bench.set_clock(T0 + timedelta(minutes=90))
    time.sleep(simulated(3))
    assert not running(bench) and bench.telemetry()[-1]["held"] is True, "a power cut does not end the stop"
    bench.reset()
    bench.wait(lambda: running(bench), 60, "the mill after somebody let it go")
    record("A stop command stops the machine and keeps it off until reset_fault: for the next farmer, in the middle of a changeover and after a power cut")


def test_a_machine_fed_by_hand_waits_for_the_ready_button_and_the_horn(bench):
    def waits(kind: str) -> None:
        bench.wait(lambda: bench.telemetry()[-1]["waiting_ready"] == kind, 30, f"{kind} waiting for the button")
        time.sleep(simulated(3))
        assert not running(bench) and bench.telemetry()[-1]["load"] is None

    bench.ask("provisioned", type="provision", secret=SECRET)  # nobody stands there
    begin_day(bench, plan(slots=[machine("mill")], mill=20.0, chaff=20.0))
    waits("mill")
    assert not bench.contactor_moves(), "not even a contactor moves"
    bench.ask("ready_pressed", type="ready")
    bench.wait(lambda: bench.telemetry()[-1]["load"] == "mill" and running(bench), 30, "the mill")
    assert bench.model.regs[M.addr("SLL")] == M.SLL_PER_STT, "the mill's settings, too, stop on the ramp when the board goes silent"
    said = [x for x in bench.log if x.startswith(("horn", "coil K2 on")) or " stop: " in x]
    assert [x.split()[0] + x.split()[-1] if x.startswith("horn") else x[:4] for x in said] == ["hornon", "hornoff", "chan", "coil"], said

    accept(bench, plan(version=2, slots=[machine("chaff")], mill=20.0, chaff=20.0))
    waits("chaff")
    bench.ask("ready_pressed", type="ready")
    bench.wait(lambda: bench.telemetry()[-1]["load"] == "chaff" and running(bench), 30, "the cutter")
    bench.cmd(type="stop")
    bench.wait(lambda: not running(bench), 10, "stopped")
    bench.cmd(type="ready")  # does not count before the reset
    reset(bench)
    waits("chaff")
    assert bench.count("ready_pressed") == 2

    accept(bench, plan(version=3, slots=[machine("idle")], mill=20.0))
    bench.ask("ready_pressed", type="ready")
    time.sleep(simulated(3) * 1.05)
    accept(bench, plan(version=4, slots=[machine("mill")], mill=20.0))
    waits("mill")

    py = PythonEdge(plan(slots=[machine("mill")], mill=8.0), contactors=True).run(3)
    for kind in ("ready_pressed", "horn"):
        assert set(bench.events(kind)[0]) == set(py.events(kind)[0])
    record("Mill and cutter start only after somebody at the machine pressed the ready button and the horn sounded for 5 seconds; a press is good for one run and for 2 minutes",
           presses=bench.count("ready_pressed"), starts=bench.count("slot_started"))


def test_the_emergency_stop_holds_after_it_is_released(bench):
    begin_day(bench, plan(slots=[machine("chaff")], chaff=8.0))
    bench.wait(lambda: bench.model.freq_hz > 40, 30, "the cutter at speed")
    bench.model.set_sto(True)
    bench.wait(lambda: bench.count("stopped") == 1, 10, "stopped")
    bench.reset()
    bench.wait(lambda: bench.count("reset_refused") == 1, 10, "reset_refused")
    bench.model.set_sto(False)
    asked = len(bench.commands)
    time.sleep(simulated(5))
    assert not running(bench) and bench.model.freq_hz == 0 and bench.count("restart") == 0, "letting the button go starts nothing"
    assert all(w & 0x0F != 0x0F for w, _ in bench.commands[asked:]) and bench.telemetry()[-1]["held"] is True
    reset(bench)
    bench.wait(lambda: bench.telemetry()[-1]["load"] == "chaff" and bench.model.freq_hz > 40, 30, "the cutter after somebody let it go")

    bench.model.state = "switched_on"  # now it stops and nobody knows why
    bench.wait(lambda: bench.count("stopped") == 2, 10, "held")
    time.sleep(simulated(3))
    assert not running(bench) and bench.count("restart") == 0
    assert [e["by"] for e in bench.events("stopped")] == ["wire", "machine"]

    py = PythonEdge(plan(slots=[machine("chaff")], chaff=8.0), contactors=True).run(3)
    py.ec.drive.model.set_sto(True)
    py.run(1)
    py.ec.acknowledge(py.t)
    for kind in ("stopped", "reset_refused"):
        assert set(bench.events(kind)[0]) == set(py.events(kind)[0])
    record("After the emergency stop is released nothing starts until somebody resets it, and a machine that stops by itself is held too",
           held_by=["wire", "machine"], restarts=0)


def test_mill_and_cutter_wait_until_the_drive_has_reported_an_emergency_stop(bench):
    """While the drive's factory bridge from P24 to STO is in, every red button is dead. The pump runs all the same."""
    bench.ask("provisioned", type="provision", secret=SECRET, helper=True, litres=0, stop_seen=False)
    p = plan(slots=[slot(m3=500.0, paid=True, minutes=10), machine("mill", 10)], budget=900.0, mill=20.0)
    begin_day(bench, p)
    bench.wait(lambda: running(bench), 20, "the pump")
    bench.wait(lambda: bench.count("stop_not_seen") == 1, 30, "the mill refused")
    time.sleep(simulated(4))
    assert not running(bench) and "K2" not in bench.closed() and bench.count("stop_not_seen") == 1 and bench.telemetry()[-1]["stop_seen"] is False
    bench.power_cut()
    bench.power_on()
    bench.set_clock(T0 + timedelta(minutes=20))
    bench.wait(lambda: bench.count("stop_not_seen") == 2, 20, "still refused after a power cut")

    bench.model.set_sto(True)
    bench.wait(lambda: bench.count("stop_seen") == 1, 10, "stop_seen")
    bench.model.set_sto(False)
    reset(bench)
    bench.wait(lambda: running(bench) and bench.telemetry()[-1]["load"] == "mill", 30, "the mill")
    bench.power_cut()
    bench.power_on()
    bench.set_clock(T0 + timedelta(minutes=60))
    bench.wait(lambda: bench.telemetry()[-1]["stop_seen"] is True and running(bench), 40, "the mill after a power cut")
    assert bench.count("stop_not_seen") == 2

    # the stop relay takes the coils of K2 and K3 away as well: that is a stop and not a contactor that broke
    n = bench.count("stopped")
    bench.model.set_sto(True)
    bench.wait(lambda: bench.count("stopped") > n, 10, "stopped")
    assert bench.events("stopped")[-1]["by"] == "wire" and bench.count("changeover_failed") == 0
    bench.wait(lambda: not bench.closed(), 5, "every coil off")

    py = PythonEdge(p, contactors=True)
    py.ec.stop_seen = False
    py.run(15)
    py.ec.drive.model.set_sto(True)
    py.run(1)
    for kind in ("stop_not_seen", "stop_seen"):
        assert set(bench.events(kind)[0]) == set(py.events(kind)[0])
    record("Mill and cutter do not start until the drive has once reported an emergency stop, because a factory bridge that is still in makes every red button dead; the "
           "pump does", refused=bench.count("stop_not_seen"))


def test_a_fault_with_an_unknown_number_holds_until_the_reset(bench):
    begin_day(bench, plan(slots=[slot(m3=50.0, paid=True)]))
    for n, lft in enumerate((0, 250), start=1):  # what LFT shows for a fault that our list does not have
        bench.wait(lambda: running(bench), 30, "running")
        time.sleep(simulated(1))
        bench.model.inject_unlisted(lft)
        bench.wait(lambda n=n: bench.count("drive_fault") == n, 10, "drive_fault")
        time.sleep(simulated(2))
        assert not running(bench) and bench.count("restart") == 0 and bench.events("drive_fault")[-1]["lft"] == lft
        reset(bench)
    bench.wait(lambda: running(bench), 30, "running after the reset")
    record("A fault whose number is not in our list stops the pump and is cleared by a reset like any other", numbers=[0, 250])


def test_charger_runs_only_when_the_drive_does_not_search(bench):
    bench.pv_kw = 3.0
    begin_day(bench, plan(slots=[slot(m3=500.0, paid=True)], budget=900.0, battery=2.0))
    bench.wait(lambda: any(20 < t["freq_hz"] < 49 for t in bench.telemetry()), 20, "tracking")
    time.sleep(simulated(4))
    n = len(bench.telemetry())
    bench.pv_kw = 4.8
    bench.wait(lambda: any(t["charger_on"] for t in bench.telemetry()[n:]), 20, "charging at full speed")
    tel = bench.telemetry()
    full = next(t for t in tel[n:] if t["freq_hz"] >= 49.5)
    on = next(t for t in tel[n:] if t["charger_on"])
    assert not any(t["charger_on"] for t in tel[:n]) and on["freq_hz"] >= 49.5
    assert minutes_between(full, on) >= 4.5, "five minutes of spare sun first"

    # a small cloud: the drive searches at 47 Hz for a few minutes, and the charger stays on
    for kw in (3.3, 4.8):
        bench.pv_kw = kw
        time.sleep(simulated(2.5))
    cloud = bench.telemetry()[len(tel):]
    assert any(45 < t["freq_hz"] < 49 for t in cloud) and min(t["freq_hz"] for t in cloud) > 45 and all(t["charger_on"] for t in cloud)

    bench.pv_kw = 1.8  # the drive really gets too little
    k = len(bench.telemetry())
    bench.wait(lambda: not bench.telemetry()[-1]["charger_on"], 10, "the drive's sun comes first")
    off = next(t for t in bench.telemetry()[k:] if not t["charger_on"])
    full = [t for t in bench.telemetry() if t["freq_hz"] >= 45 and t["ts"] < off["ts"]][-1]
    # one step here is 12 to 25 s, so the minute is only good to a step or two; the exact one is in tests/test_edge_loads.py
    assert minutes_between(on, off) < 10 and 0.7 <= minutes_between(full, off) <= 2.5, "after a minute, and not only after ten"

    accept(bench, plan(version=2, slots=[machine("idle")], battery=2.0))
    bench.wait(lambda: any(t["charger_on"] and t["load"] is None for t in bench.telemetry()[k:] if t["ts"] > off["ts"]), 40, "charging with the drive stopped")
    again = next(t for t in bench.telemetry() if t["ts"] > off["ts"] and t["charger_on"])
    assert again["freq_hz"] == 0 and minutes_between(off, again) >= 9.5, "ten minutes off first"
    accept(bench, plan(version=3, slots=[machine("idle")], battery=0.0))
    bench.wait(lambda: not bench.telemetry()[-1]["charger_on"], 10, "no battery in the plan, no charging")
    assert bench.count("load_completed") == 0, "no charger meter, so no battery figure is made up"
    seen = [t["charger_on"] for t in bench.telemetry()]
    record("The battery charger goes on after 5 minutes of spare sun and stays on or off for 10 minutes, unless the drive falls below 45 Hz for a minute",
           minutes=round(minutes_between(bench.telemetry()[0], bench.telemetry()[-1])), switches=sum(a != b for a, b in zip(seen, seen[1:], strict=False)))


def minutes_between(a: dict, b: dict) -> float:
    return (datetime.fromisoformat(b["ts"]) - datetime.fromisoformat(a["ts"])).total_seconds() / 60


# ---------------------------------------------------------------- days without a network
def test_the_clock_chip_starts_the_day_without_a_network(bench):
    bench.chip.fitted = True
    accept(bench, plan(slots=[slot(m3=3.0, paid=True)]))
    before = time.monotonic()
    bench.set_clock(T0)
    after = time.monotonic()
    bench.power_cut()
    time.sleep(3)
    bench.power_on()
    assert [b["clock"] for b in bench.events("boot")] == [None, "chip"], "the board had no time at its first start"
    bench.wait(lambda: running(bench), 30, "water, though nobody told the time")
    since, now = (datetime.fromisoformat(bench.telemetry()[-1]["ts"]) - T0).total_seconds(), time.monotonic()
    assert (now - after - 1) * SCALE <= since <= (now - before + 1) * SCALE, "the chip went on while the board had no power"
    bench.wait(lambda: bench.count("slot_completed") == 1, 30, "the receipt")
    assert bench.events("slot_completed")[0]["ts"].startswith("2024-12-10T1")
    record("With a clock chip the board knows the time after a power cut and runs the plan without a network", starts=2)


def test_a_code_typed_on_the_keypad_opens_the_booking_it_was_made_for(bench):
    p = plan(slots=[slot("B1", 9.0, minutes=30), slot("B2", 4.0, start=T0 + timedelta(minutes=30)), slot("B3", 4.0, paid=True, start=T0 + timedelta(hours=5))])
    begin_day(bench, p)

    def types(keys: str, event: str) -> dict:
        bench.ask(event, type="keys", keys=keys)
        return bench.events(event)[-1]

    code = unlock_code(SECRET.encode(), "P1", "B2", 4.0)
    assert types("123456789#", "unlock_rejected")["booking_id"] is None
    assert types(code + "7#", "unlock_rejected")["booking_id"] is None, "ten digits are no code"
    assert types("55*" + code + "#", "unlocked")["booking_id"] == "B2", "* begins again"
    assert types(code + "#", "unlock_rejected")["why"] == "used", "good once"
    typed = unlock_code(SECRET.encode(), "P1", "B1", 9.0)
    for _ in range(5):
        types("111111111#", "unlock_rejected")
    assert types(typed + "#", "unlock_rejected")["why"] == "wait", "after five wrong codes in a row nobody can go on guessing"
    time.sleep(simulated(5.5))
    bench.ask("unlocked", type="unlock", code=typed)  # the same without a booking from outside
    bench.wait(lambda: running(bench), 30, "B1's water")
    py = PythonEdge(p)
    assert py.ec.enter_code_any("123456789") is None and py.ec.enter_code_any(code) == "B2" and py.ec.enter_code_any(typed) == "B1"

    bench.cmd(type="stop")
    bench.wait(lambda: bench.telemetry()[-1]["held"], 10, "stopped")
    bench.model.set_sto(True)
    bench.wait(lambda: bench.model.regs[3240] == 30, 5, "the red button is in")
    types("0#", "reset_refused")
    bench.model.set_sto(False)
    time.sleep(simulated(1))
    types("0#", "acknowledged")
    bench.wait(lambda: running(bench), 60, "B1's water again")
    record("A 9-digit code typed on the keypad without a booking opens the one it was made for, once and in any order; after five wrong ones it waits five minutes; 0 and # is the reset at the machine, refused while the red button is in",
           typed=12, opened=2)


def test_readings_of_days_without_a_network_wait_in_flash(bench):
    begin_day(bench, plan(slots=[machine("idle")]))
    stored = lambda n: [t for k, t in bench.messages[n:] if k == "telemetry" and t.get("stored")]  # noqa: E731
    waiting = lambda: int([x for x in bench.log if x.startswith("readings waiting: ")][-1].split()[-1])  # noqa: E731
    assert waiting() == 0
    bench.power_cut()
    first = T0 - timedelta(minutes=9000)  # more than there is room for
    bench.fill_readings(calendar.timegm(first.timetuple()), 9000)
    bench.power_on()
    kept = waiting()
    assert 3 * 24 * 60 < 8064 <= kept <= 8192
    bench.offline()
    bench.set_clock_quietly(T0)
    time.sleep(simulated(4))  # and some that the board takes itself
    bench.power_cut()
    n = len(bench.messages)
    left = kept - len(stored(0))  # some went out before the link was cut
    bench.power_on()
    assert 2 <= waiting() - left <= 4 * bench.slow() + 3, "one a minute"
    bench.set_clock(T0 + timedelta(hours=8))
    bench.wait(lambda: len(stored(n)) >= 200, 60, "stored readings")
    ts = [t["ts"] for t in stored(0)]
    assert ts[0] == (T0 - timedelta(minutes=kept)).isoformat(), "the oldest have made room"
    assert ts == sorted(ts) and len(set(ts)) == len(ts)
    live = [t for k, t in bench.messages[n:] if k == "telemetry" and not t.get("stored")]
    assert live and set(live[0]) - {"active_booking", "tripped"} == set(stored(n)[0]) - {"stored"}, "what happens now does not wait"

    bench.power_cut()  # what was sent is marked, so it is not sent again
    sent, m = stored(0)[-1]["ts"], len(bench.messages)
    bench.power_on()
    bench.wait(lambda: stored(m), 30, "the next ones")
    assert sent <= stored(m)[0]["ts"] <= (datetime.fromisoformat(sent) + timedelta(minutes=5)).isoformat()
    record("Without a network one reading a minute waits in flash, through power cuts, for more than five days; the oldest goes first",
           kept=kept, days=round(kept / 1440, 1))


# ---------------------------------------------------------------- the water meter
def test_the_water_meter_decides_what_is_billed(bench):
    bench.ask("provisioned", type="provision", secret=SECRET, helper=True, litres=100)
    begin_day(bench, plan(slots=[slot("B1", 6.0, True), slot("B2", 90.0, True, start=T0 + timedelta(hours=4))], budget=500.0))
    bench.wait(lambda: bench.count("slot_completed") == 1, 60, "B1")
    done = bench.events("slot_completed")[0]
    came = bench.model.water_m3
    assert done["method"] == "meter" and 6.0 - 0.01 <= done["m3"] <= 6.1 + one_step(bench, 32)
    assert abs(done["m3"] - came) <= 0.03 * came + 0.2 + one_step(bench, 32)
    assert abs(done["drive_m3"] - came) <= 0.1 * came + one_step(bench, 32) and bench.count("meter_silent") == 0

    bench.set_clock(T0 + timedelta(hours=4))
    bench.wait(lambda: bench.model.water_m3 > came + 2, 60, "B2's water")
    bench.flow_meter.break_wire()
    bench.wait(lambda: bench.count("meter_silent") == 1, 30, "meter_silent")
    silent = bench.events("meter_silent")[0]
    assert silent["booking_id"] == "B2" and 180 <= silent["since_s"] < 260
    time.sleep(simulated(5))
    bench.flow_meter.mend()  # all the missed pulses at once: they are billed already
    time.sleep(simulated(5))
    accept(bench, plan(version=2, slots=[machine("idle")], budget=500.0))
    bench.wait(lambda: bench.count("slot_completed") == 2, 20, "B2's receipt")
    second = bench.events("slot_completed")[1]
    came = bench.model.water_m3 - came
    assert second["method"] == "drive-estimate" and abs(second["m3"] - came) <= 0.06 * came + 0.3 + one_step(bench, 32)
    assert bench.count("meter_mismatch") == 0

    bench.ask("provisioned", type="provision", secret=SECRET, helper=True, litres=60)  # the meter shows 40% less than the drive
    accept(bench, plan(version=3, slots=[slot("B3", 3.0, True, start=T0 + timedelta(hours=6))], budget=500.0))
    bench.set_clock(T0 + timedelta(hours=6))
    bench.wait(lambda: bench.count("slot_completed") == 3, 60, "B3")
    odd, third = bench.events("meter_mismatch")[0], bench.events("slot_completed")[2]
    assert odd["booking_id"] == "B3" and 0.5 < odd["meter_m3"] / odd["drive_m3"] < 0.72 and third["method"] == "meter"
    record("The water meter decides what is billed; when it is silent for 3 minutes the drive's estimate takes over, and a difference of more than 20% is reported",
           metered_m3=done["m3"], estimated_m3=second["m3"], mismatch_percent=round(100 * (1 - odd["meter_m3"] / odd["drive_m3"])))


def test_a_pump_without_contactors_only_pumps(bench):
    bench.ask("provisioned", type="provision", secret=SECRET, contactors=False)
    begin_day(bench, plan(slots=[slot(m3=3.0, paid=True)], mill=8.0))
    bench.wait(lambda: bench.count("slot_completed") == 1, 30, "water")
    accept(bench, plan(version=2, slots=[machine("mill")], mill=8.0))
    time.sleep(simulated(4))
    assert not running(bench) and not bench.contactor_moves() and bench.count("changeover") == 0
    record("A pump wired straight to the drive is run without a changeover, and mill hours are ignored")


# ---------------------------------------------------------------- another maker's controller
@pytest.fixture
def old():
    """The first kit: the pump keeps its controller. The relay runs it, and an energy meter is alone on the cable."""
    with Bench(old=True) as b:
        b.power_on()
        b.ask("provisioned", type="provision", secret=SECRET, litres=100, old_controller=True)
        b.power_cut()
        b.power_on()
        b.set_clock(T0)
        yield b
        assert not b.crashes(), "the board started again by itself"
        assert not b.commands and all(k == "K1" for _, k, _ in b.contactor_moves()), "there is no drive and no second motor"


def test_another_makers_controller_is_run_by_a_relay_and_paid_by_the_water_meter(old):
    begin_day(old, plan(slots=[slot("B1", 12.0)], mill=8.0))
    time.sleep(simulated(3))
    assert not old.old.on and old.old.m3 == 0, "nobody has paid"
    old.cmd(type="unlock", booking_id="B1", code=unlock_code(SECRET.encode(), "P1", "B1", 12.0))
    old.wait(lambda: old.old.m3 > 4, 60, "the first water")
    tel = old.telemetry()[-1]
    assert tel["state"] == "operation_enabled" and tel["power_kw"] == pytest.approx(3.7, abs=0.05) and tel["load"] == "water"
    assert "contactors" not in tel

    old.power_cut()  # the relay drops with the board
    left = old.old.m3
    assert not old.old.on and left < 12
    old.power_on()
    old.set_clock(T0 + timedelta(minutes=30))
    old.wait(lambda: old.count("slot_completed") == 1, 60, "the rest of the water")
    done, = old.events("slot_completed")
    assert done["method"] == "meter" and done["booking_id"] == "B1"
    assert done["m3"] == pytest.approx(12.0, abs=0.6 + one_step(old, 30)) and old.old.m3 == pytest.approx(12.0, abs=1.5 + 2 * one_step(old, 30))
    assert not old.old.on

    accept(old, plan(version=2, slots=[machine("mill")], mill=8.0))
    time.sleep(simulated(4))
    assert not old.old.on and old.count("changeover") == 0 and old.count("drive_not_set_up") == 0
    record("On a pump that keeps another maker's controller a relay runs it and an energy meter watches it: the paid volume comes by the water meter, "
           "also after a power cut, and mill hours are ignored", metered_m3=done["m3"], pumped_m3=round(old.old.m3, 2))


def test_power_without_water_stops_another_makers_controller(old):
    begin_day(old, plan(slots=[slot("B1", 30.0, True)]))
    old.wait(lambda: old.old.m3 > 3, 60, "water")
    before = old.old.m3
    old.old.dry = True
    old.wait(lambda: old.count("dry_run_cutoff") == 1, 60, "dry_run_cutoff")
    old.wait(lambda: not old.old.on and old.count("slot_completed") == 1, 20, "the relay to drop")
    done, = old.events("slot_completed")
    assert done["method"] == "meter" and done["m3"] <= before + 1.5 + one_step(old, 30), "nothing is billed that the meter did not count"
    assert old.telemetry()[-1]["tripped"] == "dry_run" and old.count("meter_silent") == 0
    old.old.dry = False
    time.sleep(simulated(3))
    assert not old.old.on, "somebody has to look first"
    reset(old)
    old.wait(lambda: old.old.on, 20, "the pump again")
    record("Without the speed of the pump power does not prove that water comes: after 3 minutes of power and no pulse from the water meter the pump stops, "
           "and nothing is billed for them", billed_m3=done["m3"])


@pytest.mark.parametrize("sun", [1.3, 0.8])
def test_a_dry_well_in_weak_sun_is_found_beside_another_makers_controller(old, sun):
    old.old.dry, old.old.starts_at_kw, old.pv_kw = True, 0.1, sun
    begin_day(old, plan(slots=[slot("B1", 30.0, True)]))
    old.wait(lambda: old.count("dry_run_cutoff") == 1, 120, "dry_run_cutoff")
    old.wait(lambda: not old.old.on, 20, "the relay to drop")
    assert old.count("pump_low_sun") == 2 and old.telemetry()[-1]["tripped"] == "dry_run"
    assert old.old.powered_s <= 3 * (5 * 60 + one_step(old, 1) * 3600)
    assert not any(e["m3"] for e in old.events("slot_completed")), "nobody pays for a dry pump"
    old.old.dry, old.pv_kw = False, 4.0
    time.sleep(simulated(3))
    assert not old.old.on, "somebody has to look first"
    reset(old)
    old.wait(lambda: old.old.m3 > 1, 40, "water again")
    record(f"In {sun} kW of sun a dry pump takes less than a pump needs to lift water, so power alone proves nothing: it rests after at most 5 minutes "
           "without water, and after the third time it stays off until somebody has looked", dry_minutes=round(old.old.powered_s / 60))


def test_the_red_button_beside_another_makers_controller(old):
    begin_day(old, plan(slots=[slot("B1", 60.0, True)]))
    old.wait(lambda: old.old.m3 > 1, 60, "water")
    old.red_button(True)
    old.wait(lambda: not old.old.on and old.count("stopped") == 1, 10, "the relay to drop too")
    assert old.events("stopped")[0]["by"] == "wire" and old.count("stop_seen") == 1
    old.reset()
    old.wait(lambda: old.count("reset_refused") == 1, 10, "reset_refused")
    old.red_button(False)
    time.sleep(simulated(5))
    assert not old.old.running and old.telemetry()[-1]["held"], "letting the button go starts nothing"
    old.power_cut()
    old.power_on()
    old.set_clock(T0 + timedelta(minutes=20))
    time.sleep(simulated(3))
    assert not old.old.running, "nor does a power cut"
    reset(old)
    old.wait(lambda: old.old.running, 20, "the pump again")

    old.mute = True  # and while the energy meter does not answer
    old.red_button(True)
    old.wait(lambda: not old.old.on and old.count("stopped") == 2, 20, "the relay to drop")
    old.red_button(False)
    old.mute = False
    old.wait(lambda: old.count("drive_answers") >= 1 or old.telemetry()[-1]["drive_ok"], 60, "the energy meter")
    time.sleep(simulated(3))
    assert not old.old.running and old.telemetry()[-1]["held"]
    record("Beside another maker's controller the red button opens the wire of the relay, and the board sees it on an input of its own: the pump stays off after "
           "the button is let go, after a power cut and while the energy meter is silent, until somebody resets it")


def test_a_board_that_no_longer_hears_the_energy_meter_drops_the_relay(old):
    begin_day(old, plan(slots=[slot("B1", 60.0, True)]))
    old.wait(lambda: old.old.on and old.old.m3 > 1, 60, "water")
    old.mute = True
    old.wait(lambda: not old.old.on, 30, "the relay to drop")
    old.wait(lambda: old.count("drive_silent") == 1, 10, "drive_silent")
    old.mute = False
    old.wait(lambda: old.old.on, 60, "the pump again")
    record("When the energy meter beside another maker's controller goes silent the relay drops, and the pump goes on when it answers again")


def test_another_makers_controller_that_does_nothing_is_reported_once(old):
    old.pv_kw = 0.0
    begin_day(old, plan(slots=[slot("B1", 8.0, True)]))
    old.wait(lambda: old.count("controller_idle") == 1, 60, "controller_idle")
    assert old.events("controller_idle")[0]["booking_id"] == "B1" and old.old.on and old.telemetry()[-1]["tripped"] is None
    old.pv_kw = 4.0
    old.wait(lambda: old.count("slot_completed") == 1, 60, "the water")
    assert old.count("controller_idle") == 1
    record("A controller that was told to run and takes no power for 10 minutes is reported once; the pump goes on by itself when the sun is there")


def test_the_idle_power_of_another_makers_controller_is_a_setting(old):
    """One that takes 90 W while its pump stands would be reported every evening as running on."""
    old.old.idle_kw = 0.09
    begin_day(old, plan(slots=[slot("B1", 3.0, True)]))
    old.wait(lambda: old.count("controller_runs_on") == 1, 60, "the false alarm of the usual setting")
    old.ask("provisioned", type="provision", secret=SECRET, litres=100, old_controller=True, oldIdle=0.2)
    old.power_cut()
    old.power_on()
    old.set_clock(T0 + timedelta(hours=1))
    accept(old, plan(version=2, slots=[slot("B2", 3.0, True, start=T0 + timedelta(hours=1))]))
    n = old.count("slot_completed")
    old.wait(lambda: old.count("slot_completed") > n and not old.old.on, 60, "B2's water")
    time.sleep(simulated(4))
    assert old.count("controller_runs_on") == 1, "no second one"
    record("What another maker's controller takes while its pump stands is a setting, read off the meter at the site: no false alarm", idle_kw=0.09)


def test_a_relay_that_sticks_beside_another_makers_controller_is_reported(old):
    old.old.stuck = True
    begin_day(old, plan(slots=[slot("B1", 3.0, True)]))
    old.wait(lambda: old.count("controller_runs_on") == 1, 60, "controller_runs_on")
    assert not old.old.on and old.old.running and old.count("slot_completed") == 1
    old.red_button(True)
    old.wait(lambda: old.telemetry()[-1]["held"] and old.telemetry()[-1]["power_kw"] == 0, 20, "the pump to stand")
    assert old.count("controller_runs_on") == 1
    record("A relay that sticks beside another maker's controller is reported when the pump still takes power a minute after the stop; the red button stops it all the same")


# ---------------------------------------------------------------- messages from outside
def broken_plans() -> list[object]:
    good = plan(version=9, slots=[slot(b="EVIL", paid=True)], mill=1.0)
    wrong: dict[str, list] = {
        "pump_id": [7, "", None, "P1|1"], "version": ["9", 9.5, None, [], 1e30], "budget_remaining_m3": ["100", None, {}],
        "slots": ["none", 5, None, {}, [5], ["x"], [None], [[]]], "load_kwh": ["8", [], {"mill": "8"}, {"battery": [1]}]}
    wrong_slot: dict[str, list] = {
        "start": [10, None, "", "now", "2024-12-10", "10:00", "2024-12-10T1O:00"], "end": [None, {}, "later"],
        "kind": [None, 3, "", "x" * 100, "mill|"], "booking_id": [5, [], "B" * 400, "B1\n"], "m3": ["10", []], "paid": ["yes", 1]}
    out: list[object] = [[], 5, "plan", None, True, {}]
    out += [{k: v for k, v in good.items() if k != key} for key in ("pump_id", "version", "budget_remaining_m3", "slots")]
    out += [{**good, key: v} for key, vs in wrong.items() for v in vs if not (key == "load_kwh" and v is None)]
    out += [{**good, "slots": [{k: v for k, v in good["slots"][0].items() if k != key}]} for key in ("start", "end", "kind")]
    out += [{**good, "slots": [{**good["slots"][0], key: v}]} for key, vs in wrong_slot.items() for v in vs]
    return out


def test_only_signed_messages_start_anything(bench):
    key = SECRET.encode()
    begin_day(bench, plan(slots=[machine("idle")]))
    paid = plan(version=9, slots=[slot(m3=500.0, paid=True)], mill=8.0)
    good = sign_plan(key, paid)
    wrong = [paid, {**good, "mac": "0" * 64}, {**good, "mac": 5}, {**good, "version": 10}, {**good, "budget_remaining_m3": 9999},
             {**good, "load_kwh": {"mill": 80.0}}, {**good, "slots": [{**good["slots"][0], "m3": 900.0}]},
             {**sign_plan(key, plan(version=9, slots=[slot(m3=500.0)], mill=8.0)), "slots": good["slots"]}, sign_plan(b"other", paid)]
    others = [("pump_id", sign_plan(key, {**paid, "pump_id": "P2"})), ("version", sign_plan(key, plan(version=0)))]
    for why, p in [("signature", p) for p in wrong] + others:
        n = bench.count("plan_refused")
        bench.send("plan", p)
        bench.wait(lambda n=n: bench.count("plan_refused") > n, 10, "plan_refused")
        assert bench.events("plan_refused")[-1]["why"] == why
    time.sleep(simulated(3))
    assert not running(bench) and bench.count("plan_accepted") == 1

    # numbers of every kind: Python and the board have to make the same text from them
    rnd = random.Random(7)
    for version in range(20, 40):
        slots = [slot(f"BK-{rnd.randrange(10**6)}", rnd.choice([rnd.uniform(0, 60), round(rnd.uniform(0, 60), 1), 10.25, 0.0005, 12, 1e-9]),
                      rnd.random() < 0.5, start=T0 + timedelta(hours=8, minutes=30 * k)) for k in range(6)]
        accept(bench, plan(version, rnd.uniform(0, 20_000), slots, mill=rnd.uniform(0, 20), chaff=rnd.random(), battery=3))

    accept(bench, plan(version=50, slots=[slot(m3=10.25)]))
    bench.ask("unlocked", type="unlock", booking_id="B1", code=unlock_code(key, "P1", "B1", 10.25))
    bench.wait(lambda: running(bench), 20, "the farmer's water")
    bench.cmd(type="stop")
    bench.wait(lambda: not running(bench) and bench.telemetry()[-1]["held"], 10, "a stop needs no signature")
    right = sign_command(key, "P1", "reset_fault", bench.telemetry()[-1]["stop_n"])
    commands = [({"type": "reset_fault"}, "signature"), ({**right, "stop_n": right["stop_n"] + 1}, "signature"),
                (sign_command(b"other", "P1", "reset_fault", right["stop_n"]), "signature"),
                (sign_command(key, "P1", "reset_fault", right["stop_n"] - 1), "old"),
                ({"type": "time", "local_epoch": 1733824800}, "signature"), (sign_command(key, "P1", "time", 1733800000), "old")]
    for msg, why in commands:
        bench.ask("command_refused", **msg)
        assert bench.events("command_refused")[-1]["why"] == why, msg
    assert bench.telemetry()[-1]["held"] and not running(bench)
    bench.ask("acknowledged", **right)
    bench.ask("command_refused", **right)
    bench.cmd(type="stop")
    bench.wait(lambda: bench.count("stopped") == 2, 10, "stopped again")
    bench.power_cut()  # the count is in flash
    bench.power_on()
    bench.ask("command_refused", **right)
    assert bench.events("command_refused")[-1]["why"] == "old" and bench.count("acknowledged") == 1

    py = PythonEdge(plan(slots=[slot()]))
    py.ec.receive_plan(paid)
    py.ec.command({"type": "reset_fault"}, py.t)
    for kind in ("plan_refused", "command_refused"):
        assert set(bench.events(kind)[0]) - {"ts"} == set(py.events(kind)[0]) - {"ts"}
    record("Plans, resets and the time are taken only with the right signature, for this pump and not an old one again; a stop needs none",
           refused=len(wrong) + len(others) + len(commands) + 2, signed_plans_accepted=bench.count("plan_accepted"))


def test_bad_messages_change_nothing_and_never_restart_the_board(bench):
    accept(bench, plan(version=1, slots=[slot(m3=500.0, paid=True, minutes=600)], budget=1000.0))
    bench.wait(lambda: bench.count("changeover") == 1, 20, "running")
    clocks = bench.count("clock_set")
    raw = [b"", b"not json", b'{"version": 9', b"\xff\xfe\x00\x01{", b"[" * 200, b'{"a":' * 60 + b"1" + b"}" * 60, b"}{", b'"\\u12"']
    commands = [[], 7, None, {}, {"type": 5}, {"type": "dance"}, {"type": "unlock"}, {"type": "unlock", "booking_id": 5, "code": 7},
                {"type": "unlock", "booking_id": "B" * 300, "code": "1"}, {"type": "unlock", "booking_id": "B1", "code": "1" * 3000},
                {"type": "time"}, {"type": "time", "local_epoch": "noon"}, {"type": "time", "local_epoch": -5},
                {"type": "time", "local_epoch": 1e18}, {"type": "time", "local_epoch": [1]}]
    plans = broken_plans()
    everything = [("plan", x) for x in raw] + [("cmd", x) for x in raw]
    everything += [(kind, json.dumps(d).encode()) for kind, ds in (("plan", plans), ("cmd", commands)) for d in ds]
    for kind, body in everything:
        n = bench.count("bad_message")
        bench.send_raw(f"sinchai/P1/{kind}", body)
        bench.wait(lambda seen=n: bench.count("bad_message") > seen, 10, f"a report of {kind} {body[:400]!r}")

    # too long for the MQTT buffer: the library drops it, and so does the serial stand-in
    bench.send_raw("sinchai/P1/plan", json.dumps(plan(version=9, slots=[slot(b="EVIL", paid=True)] * 90)).encode())
    bench.wait(lambda: any("too long" in x for x in bench.log), 20, "an oversized plan dropped")
    assert bench.count("plan_accepted") == 1 and bench.count("clock_set") == clocks, "no plan and no time taken over"
    t = bench.telemetry()[-1]
    assert t["active_booking"] == "B1" and running(bench) and bench.count("restart") == 0, "the farmer's water never stopped"

    # more trouble than the flash can hold while the link is down: the newest events are kept, nothing breaks
    bench.offline()
    for _ in range(80):
        bench.send_raw("sinchai/P1/cmd", b'{"type":"unlock","booking_id":"BK-2024-12-10-0001-UNKNOWN","code":"123"}')
    time.sleep(simulated(1))
    n = bench.count("unlock_rejected")
    bench.online()
    bench.wait(lambda: bench.count("unlock_rejected") >= n + 60, 60, "the last 64 events")
    assert all(e.get("type") for e in bench.events())
    assert running(bench) and bench.count("restart") == 0, "the drive was asked in time all along"

    # an unknown kind of slot is part of a good plan, but nothing runs in it
    accept(bench, plan(version=2, slots=[slot(kind="sauna", b="B7", paid=True, minutes=600)], mill=8.0, chaff=8.0))
    bench.wait(lambda: bench.count("slot_completed") == 1 and not running(bench), 10, "the pump stopped")
    time.sleep(simulated(3))
    assert not running(bench) and bench.count("slot_started") == 1

    # the largest plan that fits the buffer is accepted, replaced and still there after a power cut
    def big(version: int) -> dict:
        return plan(version=version, slots=[slot(b=f"BK-2024-12-10-{i:04d}", start=T0 + timedelta(minutes=15 * i), minutes=15) for i in range(62)])
    size = len(json.dumps(big(3), separators=(",", ":")))
    assert 7700 < size < 8150
    accept(bench, big(3))
    accept(bench, big(4))
    assert not bench.crashes(), "no restart so far"
    bench.power_cut()
    bench.power_on()
    assert bench.events("boot")[-1]["plan_version"] == 4
    record("Bad JSON, missing fields, wrong types, unknown commands and oversized plans are ignored: the pump keeps running and the board does not restart",
           bad_messages=len(everything) + 1, restarts=0, largest_plan_bytes=size)
