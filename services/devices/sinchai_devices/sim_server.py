"""SimulatedAltivar: a Modbus TCP server that behaves like an Altivar Solar ATV320 on a 5 HP pump.

Run:  uv run python -m sinchai_devices.sim_server --port 5020 --profile clear --speed 60

Profiles drive the available PV power: `clear` (bell curves of 12 hours, the first one starting with the simulator),
`demo` (the real held-out demo day from reports/proof.json, at the time of day of demo_clock.py, so an edge started with
the same --demo-clock sees the same sun), or `constant`. --speed makes the day pass faster. A small HTTP control endpoint is not
needed: faults and dry-run are injected through the platform API, which holds the model in-process,
or by writing to the simulator-only control register block described below.

Simulator-only control registers (NOT Altivar registers; outside the documented map, 60000+):
  60000 inject fault: write an LFT number; one that is not documented gives a fault without a name
  60001 dry run: 1 = well dry, 0 = water back
  60002 emergency stop (the drive's STO input): 1 = pressed, 0 = released
  60003 water meter, read only: pulses of 100 litres so far (16 bits), with an error of up to 3%
  60010 and 60011 clock chip, high and low half of its time; set by a write to 60011. 0 = there is none
A request to these is not a sign of life for the drive's own communication timer.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import struct
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import numpy as np
from pymodbus.server import StartAsyncTcpServer
from pymodbus.simulator import DataType, SimData, SimDevice

from . import altivar_map as M
from .altivar_model import AltivarModel
from .demo_clock import DAY_S, DemoClock
from .edge_kit import SimThirdPartyController
from .flow_meter import FlowMeter, SimFlowMeter

SIM_CTRL_FAULT = 60000
SIM_CTRL_DRY = 60001
SIM_CTRL_STO = 60002
SIM_METER = 60003
SIM_CHIP = 60010


class ClockChip(Protocol):
    def read(self) -> int:
        """Local time in seconds; 0 = no chip."""
        ...

    def write(self, t: int) -> None: ...


def pv_profile(kind: str, peak_kw: float = 4.2, start: float = 0.0) -> Callable[[float], float]:
    """Available PV power (kW) at a demo time in seconds; `start` is when a `clear` day began."""
    if kind == "constant":
        return lambda now: peak_kw
    if kind == "demo":
        proof = Path(__file__).resolve().parents[3] / "reports" / "proof.json"
        series = json.loads(proof.read_text())["demo_day"]["pv_actual_kw"]
        hours = [7.0 + i for i in range(len(series))]  # hourly means at the centre of their hour, as the planner reads them
        return lambda now: float(np.interp(now % DAY_S / 3600, hours, series, left=0.0, right=0.0))
    return lambda now: max(0.0, math.sin(math.pi * ((now - start) / 3600 % 12) / 12)) * peak_kw


def build_device(model: AltivarModel, device_id: int = 1, flow_meter: FlowMeter | None = None,
                 clock_chip: ClockChip | None = None) -> SimDevice:
    """`clock_chip`: the test bench for the firmware keeps its clock chip here."""
    flow_meter = flow_meter or SimFlowMeter(lambda: model.water_m3)
    addrs = sorted({a for a in model.regs} | {r.address for r in M.registers().values()
                                               if r.verified and r.address is not None})
    blocks = [SimData(address=a, values=[model.regs.get(a, 0)], datatype=DataType.REGISTERS) for a in addrs]
    blocks.append(SimData(address=SIM_CTRL_FAULT, values=[0] * 4, datatype=DataType.REGISTERS))

    blocks.append(SimData(address=SIM_CHIP, values=[0, 0], datatype=DataType.REGISTERS))
    half = [0]

    async def action(fc, start_address, address, count, registers, set_values):
        if address < SIM_CTRL_FAULT:
            model.comm_seen()
        if set_values:
            for i, v in enumerate(set_values):
                a = address + i
                if a == SIM_CTRL_FAULT and v:
                    f = M.fault_by_lft(int(v))
                    if f:
                        model.inject_fault(f.mnemonic)
                    else:
                        model.inject_unlisted(int(v))
                elif a == SIM_CTRL_DRY:
                    model.set_dry_run(bool(v))
                elif a == SIM_CTRL_STO:
                    model.set_sto(bool(v))
                elif a == SIM_CHIP:
                    half[0] = int(v)
                elif a == SIM_CHIP + 1 and clock_chip:
                    clock_chip.write(half[0] << 16 | int(v))
                else:
                    model.write(a, int(v))
        model.tick()
        for a, v in model.regs.items():
            off = a - start_address
            if 0 <= off < len(registers):
                registers[off] = v
        if 0 <= SIM_METER - start_address < len(registers):
            registers[SIM_METER - start_address] = flow_meter.pulses() & 0xFFFF
        at = SIM_CHIP - start_address
        if 0 <= at < len(registers) - 1:
            t = clock_chip.read() if clock_chip else 0
            registers[at:at + 2] = [t >> 16, t & 0xFFFF]
        return None

    return SimDevice(id=device_id, simdata=blocks, action=action)


DC_METER_POWER = 4100  # RISH DC2111 MOD, Modbus manual DMAN-00IM-1669 rev. D, p. 8: power in watts, a float in registers 4100 and 4101


def dc_meter_device(ctl: SimThirdPartyController, flow_meter: FlowMeter, asked: Callable[[], None] = lambda: None) -> SimDevice:
    """The energy meter on the cable, for the bench of the firmware; the pulses of the water meter come beside it, where the
    simulated drive has them."""
    async def action(fc, start_address, address, count, registers, set_values):
        asked()
        words = dict(zip((DC_METER_POWER, DC_METER_POWER + 1), struct.unpack(">HH", struct.pack(">f", ctl.read_kw() * 1000)), strict=True))
        words[SIM_METER] = flow_meter.pulses() & 0xFFFF
        for a, v in words.items():
            if 0 <= a - start_address < len(registers):
                registers[a - start_address] = v
        return None

    blocks = [SimData(address=DC_METER_POWER, values=[0, 0], datatype=DataType.REGISTERS),
              SimData(address=SIM_METER, values=[0], datatype=DataType.REGISTERS), SimData(address=SIM_CHIP, values=[0, 0], datatype=DataType.REGISTERS)]
    return SimDevice(id=1, simdata=blocks, action=action)


async def serve(port: int, profile: str, speed: float, factory: bool = False) -> None:
    clock = DemoClock(speed)
    model = AltivarModel(pv_kw=pv_profile(profile, start=clock.seconds()), clock=clock.seconds, factory=factory)
    model.regs[M.addr("ADD")] = 1
    device = build_device(model)

    async def ticker():
        while True:
            model.tick()
            await asyncio.sleep(0.5)

    asyncio.get_running_loop().create_task(ticker())
    print(f"SimulatedAltivar listening on 0.0.0.0:{port} (profile={profile}, speed x{speed})", flush=True)
    await StartAsyncTcpServer(context=device, address=("0.0.0.0", port))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=5020)
    ap.add_argument("--profile", default="clear", choices=["clear", "demo", "constant"])
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--factory", action="store_true",
                    help="a drive as it leaves the factory: it answers, but takes no commands over Modbus until it is set up")
    a = ap.parse_args()
    asyncio.run(serve(a.port, a.profile, a.speed, a.factory))


if __name__ == "__main__":
    main()
