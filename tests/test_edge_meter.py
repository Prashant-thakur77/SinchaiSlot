"""The water meter decides what a farmer pays; the drive's estimate is only its stand-in."""

import asyncio
import socket
import threading

import pytest
from pymodbus import FramerType
from pymodbus.server import ModbusTcpServer
from sinchai_devices.adapter import AltivarModbusAdapter
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.flow_meter import RegisterFlowMeter, SimFlowMeter
from sinchai_devices.sim_server import SIM_METER, build_device
from sinchai_edge.controller import EdgeController, MemoryUplink
from test_edge_loads import SECRET, Rig, slot


def rig(slots, meter=lambda m: SimFlowMeter(lambda: m.water_m3), **more):
    return Rig(slots, meter=meter, **more)


def test_water_is_billed_by_the_meter():
    r = rig([slot("10:00", "11:00", "water", "B1", 12.0)])
    r.run(60)
    done, = r.events("slot_completed")
    came = r.model.water_m3
    assert done["method"] == "meter" and done["m3"] == pytest.approx(came, rel=0.04, abs=0.11)
    assert done["m3"] != done["drive_m3"] and 12.0 <= done["m3"] <= 12.3
    assert not r.events("meter_silent") and not r.events("meter_mismatch")


def test_water_that_did_not_come_is_not_billed():
    """A closed valve or a broken pipe: the drive works as always, and nothing goes through the meter for a while."""
    r = rig([slot("10:00", "11:00", "water", "B1", 200.0)], meter=lambda m: SimFlowMeter(lambda: m.water_m3 / 2, error=0.0))
    r.run(40)
    assert r.edge.delivered_m3["B1"] == pytest.approx(r.model.water_m3 / 2, abs=0.2)
    r.run(25)
    odd, = r.events("meter_mismatch")
    assert odd["booking_id"] == "B1" and odd["meter_m3"] == pytest.approx(odd["drive_m3"] / 2, rel=0.05)
    assert r.events("slot_completed")[0]["method"] == "meter"


def test_a_silent_meter_is_reported_and_the_drive_estimate_takes_over():
    r = rig([slot("10:00", "11:00", "water", "B1", 200.0), slot("11:00", "11:30", "water", "B2", 200.0),
             slot("11:30", "12:00", "idle")])
    r.run(20)
    r.edge.flow_meter.break_wire()
    r.run(30)
    silent, = r.events("meter_silent")
    assert silent["booking_id"] == "B1" and 180 <= silent["since_s"] <= 200
    r.edge.flow_meter.mend()  # all the pulses of the last half hour come at once, and are not billed again
    r.run(15)
    first = r.events("slot_completed")[0]
    assert first["method"] == "drive-estimate" and first["m3"] == pytest.approx(first["drive_m3"], rel=0.04)
    r.run(30)
    assert r.events("slot_completed")[1]["method"] == "meter" and len(r.events("meter_silent")) == 1
    billed = sum(e["m3"] for e in r.events("slot_completed"))
    assert billed == pytest.approx(r.model.water_m3, rel=0.04)
    assert r.edge.budget_used_m3 == pytest.approx(billed, abs=0.3)


def test_a_meter_that_is_back_has_its_full_time_for_the_next_pulse():
    r = rig([slot("10:00", "11:00", "water", "B1", 200.0)], meter=lambda m: SimFlowMeter(lambda: m.water_m3, litres_per_pulse=1000))
    r.run(20)
    r.edge.flow_meter.break_wire()
    r.run(15)
    r.edge.flow_meter.mend()  # one pulse in two minutes, so the next look sees none
    r.run(20)
    assert len(r.events("meter_silent")) == 1 and r.edge.delivered_m3["B1"] == pytest.approx(r.model.water_m3, abs=1.5)


def test_a_pump_too_slow_to_lift_does_not_make_the_meter_silent():
    r = rig([slot("10:00", "11:00", "water", "B1", 200.0)], pv=lambda t: 0.4)
    r.run(55)
    assert r.model.water_m3 == 0 and not r.events("meter_silent") and r.edge.delivered_m3["B1"] == 0


def test_the_kind_of_reading_survives_a_restart(tmp_path):
    r = rig([slot("10:00", "11:00", "water", "B1", 200.0)], state_dir=tmp_path)
    r.edge.flow_meter.break_wire()
    r.run(10)
    assert r.events("meter_silent")
    r.edge = EdgeController("P1", r.edge.drive, SECRET, MemoryUplink(), state_dir=tmp_path, flow_meter=SimFlowMeter(lambda: r.model.water_m3))
    r.edge.load_cached_plan()
    r.run(60)
    done, = r.events("slot_completed")
    assert done["method"] == "drive-estimate" and done["m3"] > 24, "a part of it was estimated"


def test_a_register_that_starts_again_at_zero_loses_no_pulse():
    values = iter([65_530, 65_534, 3, 3, 10])
    m = RegisterFlowMeter(lambda: next(values))
    assert [m.pulses() for _ in range(5)] == [0, 4, 9, 9, 16]


def test_the_meter_of_the_drive_simulator_reaches_the_edge_over_modbus():
    model = AltivarModel(pv_kw=lambda t: 4.0)
    model.water_m3 = 12.34
    heard = []
    model.comm_seen = lambda: heard.append(1)
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]
    up, loop = threading.Event(), asyncio.new_event_loop()

    async def main():
        server = ModbusTcpServer(build_device(model), address=("127.0.0.1", port), framer=FramerType.SOCKET)
        await server.serve_forever(background=True)
        up.set()

    loop.create_task(main())
    threading.Thread(target=loop.run_forever, daemon=True).start()
    assert up.wait(10)
    drive = AltivarModbusAdapter("127.0.0.1", port)
    try:
        assert drive.read_register(SIM_METER) in range(119, 128) and not heard, "asking the meter is no sign of life for the drive"
        drive.read_telemetry()
        assert heard
    finally:
        drive.close()
        loop.call_soon_threadsafe(loop.stop)
