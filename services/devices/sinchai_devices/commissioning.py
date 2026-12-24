"""What has to be set on the drive before a controller may start a motor on it: docs/schneider/commissioning.yaml.

The solar drive leaves the factory listening to its terminals and not to Modbus, with the dry-well stop switched off. Both
controllers therefore read the settings that they can check before every start, and do not start a motor when one is wrong.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Protocol

import yaml

from . import altivar_map as M

MOTORS = ("pump", "mill", "chaff")  # index = the drive's configuration


class Reads(Protocol):
    def read_setting(self, mnemonic: str) -> int | None: ...


@lru_cache(maxsize=1)
def _sheet() -> dict:
    return yaml.safe_load((M.DOCS / "commissioning.yaml").read_text())


def settings() -> list[dict]:
    return _sheet()["settings"]


def steps() -> list[dict]:
    """What the electrician does and no controller can read."""
    return _sheet()["steps"]


def stop_test() -> list[dict]:
    """The buttons and switches that are tried one by one with a motor running."""
    return _sheet()["stop_test"]


def motors_of(s: dict) -> tuple[str, ...]:
    return {"pump": ("pump",), "mill and cutter": ("mill", "chaff")}.get(s["motors"], MOTORS)


def limits(s: dict) -> tuple[int, int]:
    lo, hi = s["raw"] if isinstance(s["raw"], list) else (s["raw"], s["raw"])
    return lo, hi


def raw_values(motor: str, factory: bool = False) -> dict[str, int]:
    """Setting -> what its register shows on a drive that is set up for this motor, or on one as it comes from the factory."""
    return {s["set"]: s["factory_raw"] if factory else s.get("set_raw", limits(s)[0])
            for s in settings() if "raw" in s and motor in motors_of(s)}


def first_wrong(drive: Reads, motor: str, contactors: bool, of_the_drive: bool | None = None) -> dict | None:
    """The first setting that does not let `motor` run, or None. `of_the_drive`: only the settings that the drive has once
    (True), or only those it keeps for each motor (False)."""
    for s in settings():
        if "raw" not in s or motor not in motors_of(s) or (s.get("contactors") and not contactors):
            continue
        if of_the_drive is not None and of_the_drive != (s["motors"] == "drive"):
            continue
        reads, (lo, hi) = drive.read_setting(s["set"]), limits(s)
        if reads is not None and not lo <= reads <= hi:
            return {"setting": s["set"], "reads": reads, "needs": s["value"]}
    return None


def table() -> list[str]:
    """The same table for the design pack and the firmware's README."""
    regs = M.registers()
    where = lambda s: ", ".join(str(regs[m].address) for m in s["set"].split(", "))  # noqa: E731
    out = ["| Setting | Register | For | Set it to | From the factory | Why | Manual | Checked before a start |", "|---|---|---|---|---|---|---|---|"]
    return out + [f"| {s['name']} ({s['set']}) | {where(s)} | {s['motors']} | {s['value']} | {s['factory']} | {s['why']} | {s['page']} | "
                  f"{('yes, with contactors' if s.get('contactors') else 'yes') if 'raw' in s else 'no'} |" for s in settings()]
