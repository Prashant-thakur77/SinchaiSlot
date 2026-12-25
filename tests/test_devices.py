import asyncio
import contextlib
import socket
import threading
import time

import pytest
from sinchai_devices import altivar_map as M
from sinchai_devices.adapter import AltivarModbusAdapter, InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.meter import DriveMeter


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def drive(pv=4.0):
    clk = FakeClock()
    m = AltivarModel(pv_kw=lambda t: pv, clock=clk)
    return InProcessAltivar(m), m, clk


def test_register_map_refuses_unverified():
    assert M.addr("CMD") == 8501 and M.addr("ETA") == 3201 and M.addr("LFT") == 7121
    with pytest.raises(KeyError):
        M.addr("SOLAR_POWER")
    assert "SOLAR_POWER" in M.unverified()


def test_cia402_start_stop_sequence():
    d, m, clk = drive()
    assert d.read_telemetry().state == "switch_on_disabled"
    d.start(50)
    for _ in range(30):
        clk.t += 1
        m.tick()
    t = d.read_telemetry()
    assert t.state == "operation_enabled"
    assert t.freq_hz == pytest.approx(50.0, abs=0.2)
    assert 3.0 < t.power_kw <= 3.8
    d.stop()
    for _ in range(30):
        clk.t += 1
        m.tick()
    assert d.read_telemetry().freq_hz == 0.0


def test_solar_limited_speed_and_low_light():
    d, m, clk = drive(pv=1.5)
    d.start(50)
    for _ in range(30):
        clk.t += 1
        m.tick()
    t = d.read_telemetry()
    assert 0 < t.freq_hz < 50
    assert t.power_kw <= 1.5 + 0.05
    m.pv_kw = lambda now: 0.2
    for _ in range(30):
        clk.t += 1
        m.tick()
    assert d.read_telemetry().freq_hz == 0.0 and m.low_light


def seconds_until(m, clk, there, dt=0.1):
    t0 = clk.t
    while not there() and clk.t < t0 + 60:
        clk.t += dt
        m.tick()
    return clk.t - t0


def test_each_motor_has_the_ramps_it_needs():
    """The pump's thrust bearing carries only on a film of water: 0 to 30 Hz and back in at most 3 s (Grundfos MS6000, p.12)."""
    d, m, clk = drive()
    d.start(50)
    assert seconds_until(m, clk, lambda: m.freq_hz >= 30) == pytest.approx(3, abs=0.2)
    seconds_until(m, clk, lambda: m.freq_hz >= 49)
    d.stop()
    seconds_until(m, clk, lambda: m.freq_hz <= 30)
    assert seconds_until(m, clk, lambda: m.freq_hz == 0) == pytest.approx(3, abs=0.2)
    d.select_configuration(1)
    seconds_until(m, clk, lambda: m.config == 1)
    d.start(50)
    assert seconds_until(m, clk, lambda: m.freq_hz >= 50) == pytest.approx(10, abs=0.3), "a stone mill starts slowly"
    m.regs[M.addr("INR")] = 2  # the ramps are then read in whole seconds
    d.stop()
    seconds_until(m, clk, lambda: m.freq_hz < 50)
    assert m.freq_hz > 49.9, "ten times slower: why the controller looks at this setting too"


def test_the_lowest_speed_is_the_pumps_own():
    from sinchai_devices.commissioning import raw_values

    lowest = {motor: raw_values(motor).get("LSP") for motor in ("pump", "mill", "chaff")}
    assert lowest == {"pump": 300, "mill": None, "chaff": None} and raw_values("pump", factory=True)["LSP"] == 0
    d, m, clk = drive()
    d.start(10)  # less than the motor may turn at
    seconds_until(m, clk, lambda: False)
    assert m.freq_hz == 0 or m.freq_hz >= 30


def test_the_current_at_full_load_is_the_one_on_the_plate():
    from sinchai_devices.design import Site

    d, m, clk = drive(pv=5.0)
    d.start(50)
    seconds_until(m, clk, lambda: m.freq_hz >= 50)
    t, plate = d.read_telemetry(), Site()
    assert t.power_kw == pytest.approx(plate.motor_kw, abs=0.05)
    assert t.current_a == pytest.approx(plate.plate_a, abs=0.15) and m.regs[M.addr("NCR")] == pytest.approx(plate.plate_a * 10, abs=1)


def test_dry_run_trips_ulf_and_reset_needs_water():
    d, m, clk = drive()
    d.start(50)
    for _ in range(20):
        clk.t += 1
        m.tick()
    m.set_dry_run(True)
    for _ in range(40):
        clk.t += 1
        m.tick()
    t = d.read_telemetry()
    assert t.state == "fault" and t.fault == "ULF" and t.fault_lft == 100
    d.reset_fault()
    assert d.read_telemetry().state == "fault"  # cause still present
    m.set_dry_run(False)
    d.reset_fault()
    assert d.read_telemetry().state == "switch_on_disabled"


def test_fault_injection_and_history():
    d, m, _ = drive()
    m.inject_fault("OHF")
    t = d.read_telemetry()
    assert t.fault == "OHF" and t.state == "fault"
    assert m.regs[M.addr("DP1")] == M.faults()["OHF"].lft_value


def test_drive_as_meter_and_calibration():
    d, m, clk = drive()
    d.start(50)
    for _ in range(30):
        clk.t += 1
        m.tick()
    meter = DriveMeter()
    est = meter.estimate(d.read_telemetry())
    assert est.consistent and est.flow_m3h == pytest.approx(30.0, rel=0.05)
    for e, true in [(30, 27.9), (25, 23.4), (28, 26.0)]:
        meter.add_calibration(e, true)
    assert 0.9 < meter.k < 0.96 and meter.k_rse is not None


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@contextlib.contextmanager
def modbus_drive(serial=False, **model):
    """The simulated drive behind a real Modbus TCP port, and an adapter connected to it. With `serial` it speaks as on a cable, and
    the cable's name comes in place of the adapter."""
    from pymodbus.framer import FramerType
    from pymodbus.server import ModbusTcpServer
    from sinchai_devices.sim_server import build_device

    port, m = _free_port(), AltivarModel(**{"pv_kw": lambda t: 4.0, **model})
    loop, up, ended = asyncio.new_event_loop(), threading.Event(), None

    async def main():
        nonlocal ended
        server = ModbusTcpServer(build_device(m), address=("127.0.0.1", port), framer=FramerType.RTU if serial else FramerType.SOCKET)
        ended = asyncio.Event()
        await server.serve_forever(background=True)
        up.set()
        await ended.wait()
        await server.shutdown()

    th = threading.Thread(target=lambda: loop.run_until_complete(main()), daemon=True)
    th.start()
    assert up.wait(10)
    a = None if serial else AltivarModbusAdapter("127.0.0.1", port=port)
    try:
        yield a or f"socket://127.0.0.1:{port}", m
    finally:
        if a:
            a.close()
        loop.call_soon_threadsafe(ended.set)
        th.join(10)


def test_modbus_tcp_end_to_end():
    from sinchai_devices.sim_server import SIM_CTRL_FAULT

    with modbus_drive() as (a, _):
        a.start(50)
        time.sleep(0.3)
        assert a.read_telemetry().state == "operation_enabled"
        a.client.write_register(SIM_CTRL_FAULT, M.faults()["OLF"].lft_value, device_id=1)
        assert a.read_telemetry().fault == "OLF"


def test_the_box_starts_on_a_serial_cable(capsys):
    """The bytes of Modbus RTU as on an RS-485 cable, carried by a socket: the serial library opens one like a cable."""
    from sinchai_edge import run

    with modbus_drive(serial=True) as (cable, m):
        a = run.connect_drive("tcp://localhost:1", cable, 19200)
        try:
            assert a.source == f"Altivar RTU {cable}" and "waiting for drive" not in capsys.readouterr().out
            line = a.client.comm_params
            assert (line.baudrate, line.bytesize, line.parity, line.stopbits) == (19200, 8, "E", 1)  # as in the wiring plan
            a.start(50)
            deadline = time.monotonic() + 5
            while a.read_telemetry().state != "operation_enabled":
                assert time.monotonic() < deadline
            assert m.state == "operation_enabled"
        finally:
            a.close()


def test_the_firmware_has_the_limits_of_the_python_controller():
    import re
    from pathlib import Path

    from sinchai_devices import commissioning as C
    from sinchai_devices.adapter import COMM_TIMEOUT_DS
    from sinchai_edge import controller as E

    h = (Path(__file__).resolve().parents[1] / "services/edge/firmware/include/config.h").read_text()
    has = {k: float(v) for k, v in re.findall(r"#define (\w+) +([\d.]+)f?\s", h)}
    for name in ("LOW_S", "PUMP_LOW_HZ", "PUMP_REST_S", "READY_S", "HORN_S", "RETRY_START_S", "METER_SILENT_S", "METER_DIFFERS"):
        assert has[name] == getattr(E, name), name
    assert has["RAMP_DOWN_MS"] / 1000 == E.RAMP_DOWN_S and has["DEAF_MS"] / 1000 == E.DEAF_S
    assert (has["WRONG_CODES"], has["CODE_WAIT_S"]) == (E.WRONG_CODES, E.CODE_WAIT_S)
    longest_ramp = max(C.limits(s)[1] / 10 for s in C.settings() if s["set"] == "DEC")
    assert COMM_TIMEOUT_DS / 10 + longest_ramp + 5 <= E.RAMP_DOWN_S, "no motor turns any more when the contactors open"


def test_the_firmware_checks_the_settings_of_the_commissioning_table():
    import re
    from pathlib import Path

    from sinchai_devices import commissioning as C

    h = (Path(__file__).resolve().parents[1] / "services/edge/firmware/include/commissioning.h").read_text()
    rows = re.findall(r'\{"(\w+)", (\d+), (\d+), (\d+), ([A-Z |]+), (true|false), "(.*)"\}', h)
    who = {"drive": "ONCE", "each": "EACH", "pump": "PUMP", "mill and cutter": "MILL | CUTTER"}
    assert rows == [(s["set"], str(M.addr(s["set"])), *map(str, C.limits(s)), who[s["motors"]], str(bool(s.get("contactors"))).lower(), s["value"])
                    for s in C.settings() if "raw" in s]
    assert "\n".join(C.table()) in (Path(__file__).resolve().parents[1] / "services/edge/firmware/README.md").read_text()
    for s in C.settings():
        assert s["page"] and s["why"] and all(M.registers()[m].verified for m in s["set"].split(", ")), s["set"]
        if "raw" in s:
            lo, hi = C.limits(s)
            assert lo <= s.get("set_raw", lo) <= hi
