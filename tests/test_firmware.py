"""The ESP32 firmware binary against the same rules as the Python edge.

Each test runs the compiled firmware in the ESP32 emulator, talking Modbus RTU to the Altivar simulator
(tests/firmware_bench.py). Skipped when the firmware is not built or the emulator is not installed.
`make firmware-evidence` runs them and writes reports/firmware.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from firmware_bench import BUILD, SCALE, Bench, available
from sinchai_devices.adapter import InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.changeover import Changeover, SimContactors
from sinchai_edge.controller import EdgeController, MemoryUplink, unlock_code

SECRET = "test-secret"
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
        self.ec = EdgeController("P1", drive, SECRET.encode(), MemoryUplink(), output=Changeover(drive, self.k) if contactors else None)
        self.ec.receive_plan(json.loads(json.dumps(p)))

    def run(self, minutes: float) -> PythonEdge:
        end = self.t + timedelta(minutes=minutes)
        while self.t < end:
            self.t += timedelta(seconds=1 if self.ec.switching else 10)
            self.ec.step(self.t)
        return self

    def events(self, type_: str) -> list[dict]:
        return [{k: v for k, v in e.items() if k != "kind"} for e in self.ec.events if e.get("type") == type_]


@pytest.fixture
def bench():
    with Bench() as b:
        b.power_on()
        b.ask("provisioned", type="provision", secret=SECRET)
        b.set_clock(T0)
        yield b
        assert not b.crashes(), "the board started again by itself"


def accept(b: Bench, p: dict) -> None:
    n = b.count("plan_accepted")
    b.send("plan", p)
    b.wait(lambda: b.count("plan_accepted") > n, 10, "plan_accepted")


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
def evidence():
    yield
    out = os.getenv("FIRMWARE_EVIDENCE")
    if out and RESULTS:
        Path(out).write_text(json.dumps({
            "what": "ESP32 firmware binary run in the ESP32 emulator, Modbus RTU to the simulated Altivar drive",
            "not_shown": "No physical board, drive or contactor. The emulator has no radio, so messages use the serial port instead "
                         "of Wi-Fi. The contactors are simulated in the emulated build, and at 60x speed a changeover looks longer than it is.",
            "firmware_sha256": hashlib.sha256((BUILD / "firmware.bin").read_bytes()).hexdigest(),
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
    code = unlock_code(SECRET.encode(), "P1", "B1", 10.0, 0)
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
    record("The groundwater budget stops the pump even inside a paid slot", budget_m3=5.0, pumped_m3=round(used, 2))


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


def test_unpaid_water_goes_to_the_mill_until_the_farmer_pays(bench):
    begin_day(bench, plan(slots=[slot(m3=6.0)], mill=8.0))
    bench.wait(lambda: any(t["load"] == "mill" and t["power_kw"] > 3 for t in bench.telemetry()), 20, "mill on unpaid water")
    assert bench.telemetry()[-1]["budget_left_m3"] == 100, "no water"
    time.sleep(simulated(5))
    bench.ask("unlocked", type="unlock", booking_id="B1", code=unlock_code(SECRET.encode(), "P1", "B1", 6.0, 0))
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
    record("After a power cut the caps and the day's energy are read from flash, all contactors are open, and the mill gets only the rest",
           cap_kwh=2.0, before_cut_kwh=round(before, 2), firmware_kwh=done["kwh"], drive_kwh=round(bench.kwh[1] - unseen, 2))


def test_stuck_contactor_stops_everything_until_someone_looks(bench):
    caps = {"budget": 500.0, "mill": 20.0, "chaff": 20.0}
    begin_day(bench, plan(slots=[slot(m3=500.0, paid=True)], **caps))
    bench.wait(lambda: bench.count("changeover") == 1, 20, "pump running")
    bench.ask("contactor_set", type="contactor", stuck_closed="K1")
    accept(bench, plan(version=2, slots=[machine("mill")], **caps))
    bench.wait(lambda: bench.count("changeover_failed") == 1, 40, "changeover_failed")
    failed = bench.events("changeover_failed")[0]
    assert failed["why"] == "K1 stuck closed (FCF1): changeover stopped, all coils off"
    assert [s for s, _ in bench.steps()[-1]] == ["stop", "zero", "open", "failed"]
    assert bench.closed() == {"K1"} and bench.contactor_moves()[-1] == ("coil", "K1", False)
    moves, asked = len(bench.contactor_moves()), len(bench.commands)
    time.sleep(simulated(4))
    assert not running(bench) and len(bench.contactor_moves()) == moves, "nothing is switched any more"
    assert all(w & 0x0F != 0x0F for w, _ in bench.commands[asked:]), "and nothing is started"

    bench.ask("acknowledged", type="reset_fault")  # reset, but the contactor still sticks
    bench.wait(lambda: bench.count("changeover_failed") == 2, 20, "the same failure again")
    assert len(bench.contactor_moves()) == moves and not running(bench)

    bench.ask("contactor_set", type="contactor")  # freed by the operator, then acknowledged
    bench.ask("acknowledged", type="reset_fault")
    bench.wait(lambda: bench.telemetry()[-1]["load"] == "mill", 20, "mill running")
    assert bench.closed() == {"K2"} and bench.events("acknowledged")[-1]["fault"] == "changeover"

    bench.ask("contactor_set", type="contactor", fails_to_close="K3")
    accept(bench, plan(version=3, slots=[machine("chaff")], **caps))
    bench.wait(lambda: bench.count("changeover_failed") == 3, 20, "K3 does not close")
    assert bench.events("changeover_failed")[-1]["why"] == "K3 did not close within DBS (FCF2)"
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
    record("A drive that does not start, or stops by itself, is started again every 30 seconds",
           failed_starts=bench.count("start_failed"), restarts=1)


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
    bench.cmd(type="reset_fault")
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
    bench.cmd(type="reset_fault")
    bench.wait(lambda: running(bench), 60, "the mill after somebody let it go")
    record("A stop command stops the machine and keeps it off until reset_fault: for the next farmer, in the middle of a changeover and after a power cut")


def test_charger_runs_only_when_the_drive_does_not_search(bench):
    bench.pv_kw = 3.0
    begin_day(bench, plan(slots=[slot(m3=500.0, paid=True)], budget=900.0, battery=2.0))
    bench.wait(lambda: any(20 < t["freq_hz"] < 49 for t in bench.telemetry()), 20, "tracking")
    time.sleep(simulated(4))
    n = len(bench.telemetry())
    bench.pv_kw = 4.8
    bench.wait(lambda: any(t["charger_on"] and t["freq_hz"] >= 49.5 for t in bench.telemetry()[n:]), 10, "charging at full speed")
    accept(bench, plan(version=2, slots=[machine("idle")], battery=2.0))
    n = len(bench.telemetry())
    bench.wait(lambda: any(t["charger_on"] and t["freq_hz"] == 0 and t["load"] is None for t in bench.telemetry()[n:]), 20,
               "charging with the drive stopped")
    seen = bench.telemetry()
    assert not [t for t in seen if t["charger_on"] and 0 < t["freq_hz"] < 49.5], "two trackers must never work on one string"
    accept(bench, plan(version=3, slots=[machine("idle")], battery=0.0))
    bench.wait(lambda: not bench.telemetry()[-1]["charger_on"], 10, "no battery in the plan, no charging")
    assert bench.count("load_completed") == 0, "no charger meter, so no battery figure is made up"
    record("The battery charger is enabled only at full speed or with the drive stopped and nothing to run",
           readings=len(seen), charging=sum(t["charger_on"] for t in seen), while_searching=0)


def test_a_pump_without_contactors_only_pumps(bench):
    bench.ask("provisioned", type="provision", secret=SECRET, contactors=False)
    begin_day(bench, plan(slots=[slot(m3=3.0, paid=True)], mill=8.0))
    bench.wait(lambda: bench.count("slot_completed") == 1, 30, "water")
    accept(bench, plan(version=2, slots=[machine("mill")], mill=8.0))
    time.sleep(simulated(4))
    assert not running(bench) and not bench.contactor_moves() and bench.count("changeover") == 0
    record("A pump wired straight to the drive is run without a changeover, and mill hours are ignored")


# ---------------------------------------------------------------- messages from outside
def broken_plans() -> list[object]:
    good = plan(version=9, slots=[slot(b="EVIL", paid=True)], mill=1.0)
    wrong: dict[str, list] = {
        "pump_id": [7, "P2", None], "version": ["9", 9.5, None, [], 1e30], "budget_remaining_m3": ["100", None, {}],
        "slots": ["none", 5, None, {}, [5], ["x"], [None], [[]]], "load_kwh": ["8", [], {"mill": "8"}, {"battery": [1]}]}
    wrong_slot: dict[str, list] = {
        "start": [10, None, "", "now", "2024-12-10", "10:00", "2024-12-10T1O:00"], "end": [None, {}, "later"],
        "kind": [None, 3, "", "x" * 100], "booking_id": [5, [], "B" * 400], "m3": ["10", []], "paid": ["yes", 1]}
    out: list[object] = [[], 5, "plan", None, True, {}]
    out += [{k: v for k, v in good.items() if k != key} for key in ("pump_id", "version", "budget_remaining_m3", "slots")]
    out += [{**good, key: v} for key, vs in wrong.items() for v in vs if not (key == "load_kwh" and v is None)]
    out += [{**good, "slots": [{k: v for k, v in good["slots"][0].items() if k != key}]} for key in ("start", "end", "kind")]
    out += [{**good, "slots": [{**good["slots"][0], key: v}]} for key, vs in wrong_slot.items() for v in vs]
    return out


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
