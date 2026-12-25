"""Edge controller tests, including fully offline operation."""

from datetime import datetime, timedelta

import pytest
from sinchai_devices.adapter import InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel
from sinchai_edge.controller import EdgeController, MemoryUplink, unlock_code
from sinchai_edge.signing import sign_command, sign_plan

SECRET = b"test-secret"


class Clock:
    def __init__(self, t):
        self.t = t

    def mono(self):
        return (self.t - datetime(2024, 1, 1)).total_seconds()


def setup(tmp_path=None, pv=4.0, m3=10.0, budget=100.0, paid=False):
    clk = Clock(datetime(2024, 12, 10, 10, 0))
    model = AltivarModel(pv_kw=lambda t: pv, clock=clk.mono)
    up = MemoryUplink()
    ec = EdgeController("P1", InProcessAltivar(model), SECRET, up, state_dir=tmp_path)
    plan = {"pump_id": "P1", "version": 1, "budget_remaining_m3": budget, "slots": [
        {"start": "2024-12-10T10:00", "end": "2024-12-10T11:00", "kind": "water", "booking_id": "B1", "m3": m3,
         "paid": paid},
        {"start": "2024-12-10T11:00", "end": "2024-12-10T12:00", "kind": "mill"},
    ]}
    ec.receive_plan(sign_plan(SECRET, plan))
    return ec, model, up, clk


def run(ec, clk, minutes, step_s=10):
    for _ in range(int(minutes * 60 / step_s)):
        clk.t += timedelta(seconds=step_s)
        ec.step(clk.t)


def test_unpaid_slot_does_not_run():
    ec, model, up, clk = setup()
    run(ec, clk, 5)
    assert model.state != "operation_enabled"
    assert ec.delivered_m3.get("B1", 0) == 0


def test_unlock_code_runs_and_stops_at_volume():
    ec, model, up, clk = setup(m3=10.0)
    code = unlock_code(SECRET, "P1", "B1", 10.0)
    assert not ec.enter_code("B1", "000000000")
    assert ec.enter_code("B1", code)
    assert not ec.enter_code("B1", code)  # replay rejected
    run(ec, clk, 40)
    assert ec.delivered_m3["B1"] == pytest.approx(10.0, abs=0.6)
    done = [e for e in ec.events if e.get("type") == "slot_completed"]
    assert done and done[0]["m3"] > 9.0


def test_offline_operation_buffers_and_flushes(tmp_path):
    ec, model, up, clk = setup(tmp_path, paid=True, m3=8.0)
    up.connected = False
    run(ec, clk, 30)
    assert ec.delivered_m3["B1"] > 7.0
    assert {p["type"] for p in ec.outbox.kept} >= {"slot_started", "slot_completed"} and 29 <= len(ec.readings) <= 31
    assert not any(p.get("type") == "slot_completed" for _, p in up.sent)
    up.connected = True
    ec.flush()
    assert len(ec.outbox) == len(ec.readings) == 0
    assert any(p.get("type") == "slot_completed" for _, p in up.sent)
    kept = [p for t, p in up.sent if t.endswith("telemetry")]
    assert len(kept) >= 29 and all(p["stored"] for p in kept) and len({p["ts"][:16] for p in kept}) == len(kept)


def test_plan_survives_restart(tmp_path):
    ec, model, up, clk = setup(tmp_path, paid=True)
    ec2 = EdgeController("P1", ec.drive, SECRET, MemoryUplink(), state_dir=tmp_path)
    ec2.load_cached_plan()
    assert ec2.plan and ec2.plan.version == 1 and ec2.plan.slots[0].paid


def test_water_without_a_receipt_stays_on_the_limit_when_a_new_plan_comes(tmp_path):
    """The platform takes receipts off the limit. What the pump gave since the last one it learns only later."""
    ec, _, _, clk = setup(tmp_path, paid=True, m3=50.0, budget=30.0)
    run(ec, clk, 20)
    given = ec.delivered_m3["B1"]
    assert given > 5
    plan = {**ec.plan.to_json(), "version": 2}
    ec.receive_plan(sign_plan(SECRET, plan))
    assert ec._budget_left() == pytest.approx(30.0 - given)
    run(ec, clk, 120)
    assert ec.delivered_m3["B1"] == pytest.approx(30.0, abs=0.5), "never more than the limit, however often the plan changes"
    ec.receive_plan(sign_plan(SECRET, {**plan, "version": 3, "budget_remaining_m3": 12.0}))
    assert ec._budget_left() == 12.0, "that water has its receipt, so the platform has counted it"


def test_budget_cutoff():
    ec, model, up, clk = setup(paid=True, m3=50.0, budget=5.0)
    run(ec, clk, 40)
    assert ec.delivered_m3["B1"] <= 5.5
    assert model.state != "operation_enabled"


def test_dry_run_cutoff():
    ec, model, up, clk = setup(paid=True, m3=50.0)
    run(ec, clk, 2)
    model.set_dry_run(True)
    run(ec, clk, 3)
    assert ec.tripped in ("dry_run", "ULF")
    assert any(e.get("type") in ("dry_run_cutoff", "drive_fault") for e in ec.events)
    assert model.state != "operation_enabled"


def test_a_reset_before_the_controller_has_seen_the_fault_still_clears_it():
    ec, model, up, clk = setup(paid=True, m3=50.0)
    run(ec, clk, 2)
    model.inject_fault("OHF")
    ec.acknowledge(clk.t)  # pressed before the next step
    assert model.fault is None and ec.tripped is None
    assert [e["type"] for e in ec.events if e["kind"] == "event" and e.get("fault") == "OHF"] == ["drive_fault", "acknowledged"]
    run(ec, clk, 3)
    assert model.state == "operation_enabled"  # and the slot goes on


def test_older_plan_version_ignored():
    ec, model, up, clk = setup()
    ec.receive_plan(sign_plan(SECRET, {"pump_id": "P1", "version": 0, "budget_remaining_m3": 1, "slots": []}))
    assert ec.plan.version == 1


def _two_slot_plan(version=1, m3=20.0):
    return sign_plan(SECRET, {"pump_id": "P1", "version": version, "budget_remaining_m3": 100.0, "slots": [
        {"start": "2024-12-10T10:00", "end": "2024-12-10T10:30", "kind": "water", "booking_id": "B1", "m3": m3, "paid": True},
        {"start": "2024-12-10T10:30", "end": "2024-12-10T11:00", "kind": "water", "booking_id": "B1", "m3": m3, "paid": True},
        {"start": "2024-12-10T11:00", "end": "2024-12-10T11:30", "kind": "water", "booking_id": "B1", "m3": m3, "paid": True}]})


def test_back_to_back_slots_of_one_farmer_are_one_run(tmp_path):
    ec, model, up, clk = setup(tmp_path)
    ec.receive_plan(_two_slot_plan(version=2))
    run(ec, clk, 20)
    ec.receive_plan(_two_slot_plan(version=3))  # a re-plan does not interrupt the farmer whose water is running
    run(ec, clk, 50)
    started = [e for e in ec.events if e.get("type") == "slot_started"]
    done = [e for e in ec.events if e.get("type") == "slot_completed"]
    assert len(started) == 1 and len(done) == 1
    assert done[0]["m3"] == pytest.approx(20.0, abs=0.6)
    assert done[0]["start"][:16] == "2024-12-10T10:00" and done[0]["ts"] > done[0]["start"]


def test_restart_in_mid_run_keeps_the_start_time_and_the_energy(tmp_path):
    ec, model, up, clk = setup(tmp_path)
    ec.receive_plan(_two_slot_plan(version=2))
    run(ec, clk, 15)
    kwh = ec.kwh_by_booking["B1"]
    ec2 = EdgeController("P1", ec.drive, SECRET, MemoryUplink(), state_dir=tmp_path)
    ec2.load_cached_plan()
    assert ec2.kwh_by_booking["B1"] == pytest.approx(kwh, abs=0.04)  # saved every 30 s
    run(ec2, clk, 60)
    done = [e for e in ec2.events if e.get("type") == "slot_completed"]
    assert len(done) == 1 and done[0]["start"][:16] == "2024-12-10T10:00"
    assert done[0]["kwh"] > kwh


def test_events_that_wait_for_a_network_survive_a_power_cut(tmp_path):
    ec, model, up, clk = setup(tmp_path, paid=True, m3=8.0)
    up.connected = False
    run(ec, clk, 30)
    waiting = list(ec.outbox.kept)
    assert "slot_completed" in {e["type"] for e in waiting}
    with (tmp_path / "events.jsonl").open("a") as f:
        f.write('{"type": "slot_com')  # the power went while this line was written
    again = EdgeController("P1", ec.drive, SECRET, MemoryUplink(), state_dir=tmp_path)
    again.load_cached_plan()
    again.step(clk.t)
    assert [p for t, p in again.uplink.sent if t.endswith("event")][:len(waiting)] == waiting, "all of them, the oldest first"
    assert not (tmp_path / "events.jsonl").exists()


def test_a_run_that_the_power_cut_short_ends_when_it_was_last_seen(tmp_path):
    ec, model, up, clk = setup(tmp_path)
    ec.receive_plan(_two_slot_plan(version=2))
    run(ec, clk, 15)
    ec2 = EdgeController("P1", ec.drive, SECRET, MemoryUplink(), state_dir=tmp_path)
    ec2.load_cached_plan()
    clk.t += timedelta(hours=5)  # nobody has the pump now
    run(ec2, clk, 1)
    done, = [e for e in ec2.events if e.get("type") == "slot_completed"]
    assert done["start"][:16] == "2024-12-10T10:00" and "2024-12-10T10:14" <= done["ts"] <= "2024-12-10T10:15:00"
    assert done["m3"] == pytest.approx(ec.delivered_m3["B1"], abs=0.4) and not ec2.run_start


def test_messages_wait_for_the_control_loop_and_a_bad_one_is_skipped(capsys, tmp_path):
    from queue import SimpleQueue

    from sinchai_edge.run import serve

    ec, _, _, clk = setup(tmp_path)
    inbox: SimpleQueue = SimpleQueue()
    on_cmd = lambda msg: ec.command(msg, clk.t)  # noqa: E731
    for msg in ({"type": "unlock"}, None, {"type": "no such thing"}, {"type": "stop"}):
        inbox.put((on_cmd, msg))
    serve(inbox, 0.05)
    assert ec.held and capsys.readouterr().out.count("ignored a message") == 2
    inbox.put((on_cmd, sign_command(SECRET, "P1", "reset_fault", ec.stop_n)))
    serve(inbox, 0.05)
    assert not ec.held
