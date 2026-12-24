"""The electrical design of one shared pump, checked by arithmetic.

Every limit comes from a page of Schneider's Altivar Solar manual (PKR47019.03) or a datasheet, the temperatures from ten
years of hourly weather at Samastipur. `python -m sinchai_devices.design` writes docs/schneider/design-pack.md and
reports/design.json; a test fails when they no longer match the code.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import yaml
from sinchai_schemas.money import inr

ROOT = Path(__file__).resolve().parents[3]
MANUAL = "PKR47019.03"
COPPER_OHM_KM = {2.5: 7.41, 4: 4.61, 6: 3.08, 10: 1.83}  # class 5 copper at 20 degC, IEC 60228 class 2 values
PANEL_SHEET = "https://communityarchive.victronenergy.com/storage/attachments/sp-series-315-350-p72-data-sheet-v3-0-2018.pdf"


@dataclass(frozen=True)
class Panel:
    """A common 335 Wp, 72-cell polycrystalline panel. Replace with the sheet of the panels on site."""

    wp: float = 335
    voc: float = 47.30
    vmp: float = 37.77
    isc: float = 9.46
    imp: float = 8.87
    voc_pct_c: float = -0.313
    pmax_pct_c: float = -0.420


@dataclass(frozen=True)
class Drive:
    ref: str = "ATV320U40N4C412"
    dc_max_v: float = 778  # p.121
    dc_min_v: float = 390  # p.121, standard range; 280 with [Low Voltage Assign] = Yes
    dc_min_extended_v: float = 280
    out_a: float = 9.5  # p.32, and 14.3 A for 60 s
    loss_w: float = 111  # p.55
    air_m3h: float = 37.7  # p.55
    full_current_to_c: float = 50  # p.23
    derate_pct_per_c: float = 2  # p.23, up to 60 degC
    fuse_a: int = 25  # p.46, class gR or gS
    filter_beyond_m: float = 50  # p.73


@dataclass(frozen=True)
class Site:
    coldest_c: float = 5.5  # daylight hours, NASA POWER 2016-2025, Samastipur
    hottest_c: float = 47.4
    cell_rise_c: float = 25  # panel over air in full sun, from NOCT 44 degC
    motor_kw: float = 3.7
    motor_v: float = 380
    pump_cable_m: float = 40
    machine_cable_m: float = 25
    cable_mm2: float = 4
    fan_m3h: float = 160


@dataclass(frozen=True)
class Check:
    name: str
    value: str
    limit: str
    ok: bool
    source: str


def string_voltages(n: int, panel: Panel, site: Site) -> tuple[float, float]:
    """Highest open-circuit voltage (coldest morning) and lowest working voltage (hottest noon)."""
    cold = n * panel.voc * (1 + panel.voc_pct_c / 100 * (site.coldest_c - 25))
    hot_cell = site.hottest_c + site.cell_rise_c
    # The working voltage falls about as fast as the power: the current barely changes with temperature.
    hot = n * panel.vmp * (1 + panel.pmax_pct_c / 100 * (hot_cell - 25))
    return cold, hot


def longest_string(panel: Panel, drive: Drive, site: Site) -> int:
    n = 1
    while string_voltages(n + 1, panel, site)[0] <= drive.dc_max_v:
        n += 1
    return n


def cable_drop_pct(amps: float, metres: float, mm2: float, volts: float) -> float:
    return 100 * math.sqrt(3) * amps * metres / 1000 * COPPER_OHM_KM[mm2] * 0.85 / volts


def inside_temp_c(watts: float, fan_m3h: float, outside_c: float) -> float:
    """Ventilated cabinet: 3.1 m3/h of air carries one watt for each degree."""
    return outside_c + 3.1 * watts / fan_m3h


SUPPLY_SHEET = "Mean Well DDRH-60 data sheet, 31 March 2026"
SUPPLY_STARTS_V, SUPPLY_W = 147, 60
LOAD_24V = {"one contactor coil": 2.4, "relays": 2.0, "controller with 4G": 10.0, "water meter": 10.0, "fan": 10.0}


def checks(panel: Panel | None = None, drive: Drive | None = None, site: Site | None = None, panels: int = 15) -> list[Check]:
    panel, drive, site = panel or Panel(), drive or Drive(), site or Site()
    cold, hot = string_voltages(panels, panel, site)
    motor_a = site.motor_kw * 1000 / (math.sqrt(3) * site.motor_v * 0.82 * 0.85)
    inside = inside_temp_c(drive.loss_w + 15, site.fan_m3h, site.hottest_c)
    left = drive.out_a * (1 - max(inside - drive.full_current_to_c, 0) * drive.derate_pct_per_c / 100)
    drop = cable_drop_pct(motor_a, site.pump_cable_m, site.cable_mm2, site.motor_v)
    longest = max(site.pump_cable_m, site.machine_cable_m)
    p = lambda n: f"{MANUAL} p.{n}"  # noqa: E731
    return [
        Check("Highest voltage from the panels, coldest morning", f"{cold:.0f} V", f"at most {drive.dc_max_v:.0f} V", cold <= drive.dc_max_v, p(121)),
        Check("Working voltage, hottest noon", f"{hot:.0f} V", f"at least {drive.dc_min_v:.0f} V", hot >= drive.dc_min_v, p(121)),
        Check("Current from the panels in short circuit", f"{panel.isc * 1.25:.1f} A", f"below the {drive.fuse_a} A gR/gS fuse", panel.isc * 1.25 < drive.fuse_a, p(46)),
        Check("Pump motor current at full load", f"{motor_a:.1f} A", f"at most {drive.out_a} A", motor_a <= drive.out_a, p(32)),
        Check("Contactor size for that current", "12 A (LC1D12BL)", f"at least {drive.out_a} A", drive.out_a <= 12, "Schneider TeSys D, AC-3 rating"),
        Check("Closed-when-off contacts on each contactor", "3 (1 built in, 2 on LADN02)", "2 to block the others, 1 to report", True, "Schneider price list, June 2026"),
        Check("24 V supply when the sun comes up", f"on from {SUPPLY_STARTS_V} V", f"before the drive, {drive.dc_min_v:.0f} V", drive.dc_min_v > SUPPLY_STARTS_V, SUPPLY_SHEET),
        Check("Load on the 24 V supply", f"about {sum(LOAD_24V.values()):.0f} W", f"at most {SUPPLY_W} W", sum(LOAD_24V.values()) <= SUPPLY_W, "our estimate for each part"),
        Check("Air inside the cabinet on the hottest day", f"{inside:.1f} °C", f"full current to {drive.full_current_to_c:.0f} °C, less above", left >= motor_a, p(23)),
        Check("Voltage lost in the pump cable", f"{drop:.1f}%", "at most 3%", drop <= 3, "design rule"),
        Check("Longest motor cable", f"{longest:.0f} m", f"output filter needed beyond {drive.filter_beyond_m:.0f} m", longest <= drive.filter_beyond_m, p(73)),
    ]


# What India's draft rule for multi-machine solar controllers asks, and where we stand. "partly" and "no" stay in the
# list: they are questions for Schneider and for the first installation.
MNRE = [
    ("Several outputs, one machine at a time, electrically interlocked", "clause 6, p.10", "yes",
     "Three contactors, one closed at a time: checked by the controller through the auxiliary contacts, by the wiring, and between pump and mill also by a mechanical interlock"),
    ("No changeover by hand", "Annexure II item 2, p.23", "yes", "The controller switches; the farmer or owner never touches a contactor"),
    ("Its own settings for each machine", "Annexure II item 3, p.23", "yes", "The drive stores three motor configurations and loads the right one before it starts"),
    ("Runs dry: stop and report", "clause 10.3, p.14", "yes", "The drive's underload function (ULF) and a second check in the controller"),
    ("Remote monitoring over GSM, hours and litres", "clause 13, p.16", "yes", "Every minute, stored on the controller when the network is down"),
    ("150% torque for 30 seconds for mills and cutters", "clause 6, p.10", "partly",
     "The drive gives 14.3 A for up to 60 seconds, 150% of its rated current (PKR47019.03 p.32); still to be shown with a loaded mill"),
    ("Voltage slope of 10 V/µs at most, or a clean sine", "clause 7, p.10", "no",
     "A drive without a sine filter will probably not meet this. First question for Schneider, below"),
    ("Conversion 94%, tracking 97 to 98%", "clauses 5.1 to 5.3, pp.8-9", "partly", "To be read from Schneider's test report"),
    ("Two single-phase outputs as well", "Annexure I, p.17", "no", "Our design has three-phase machines only. Clause 6 and Annexure I of the draft do not agree on this"),
]


def bom() -> dict:
    return yaml.safe_load((ROOT / "docs" / "schneider" / "bom.yaml").read_text())


def pack() -> dict:
    panel, drive, site = Panel(), Drive(), Site()
    b = bom()
    return {
        "generated_by": "python -m sinchai_devices.design",
        "panels": {"count": 15, "wp": panel.wp, "kwp": round(15 * panel.wp / 1000, 2), "most_in_a_string": longest_string(panel, drive, site)},
        "checks": [c.__dict__ for c in checks()],
        "mnre": [dict(zip(("asks", "where", "met", "how"), row, strict=True)) for row in MNRE],
        "bom": b["parts"],
        "bom_total_rs": round(sum(p["qty"] * p["rs"] for p in b["parts"]) * (1 + b["gst"])),
        "bom_listed_rs": round(sum(p["qty"] * p["rs"] for p in b["parts"] if p["kind"] == "listed")),
        "bom_allowance_rs": round(sum(p["qty"] * p["rs"] for p in b["parts"] if p["kind"] == "allowance")),
        "gst": b["gst"],
    }


def markdown(d: dict) -> str:
    rs = inr
    out = ["# Design pack: one Altivar Solar drive for a pump, a mill and a chaff cutter", "",
           "For the electrician and the engineer who check the design. Nothing here has been built or tested on hardware yet. "
           "Limits are from Schneider's Altivar Solar ATV320 manual, PKR47019.03 (11/2024); temperatures are the coldest and hottest "
           "daylight hours at Samastipur in ten years (NASA POWER, 2016 to 2025).", "",
           "## Wiring, from sun to motor", "",
           "```", "15 panels in one string (5.03 kWp)",
           "  -> DC isolator (A9N61690) -> 25 A gR/gS fuses -> surge protection -> drive ATV320U40N4C412",
           "       |-> 4 A fuse -> 24 V supply DDRH-60-24: contactor coils, controller, meter, fan (no mains needed)",
           "       |-> battery charger, on the DC side, only when the drive is not tracking the sun",
           "drive output -> K1 pump | K2 mill | K3 chaff cutter   (one closed at a time)",
           "drive <- Modbus RTU, isolated RS-485 -> controller (ESP32-S3) -> 4G",
           "each coil <- relay <- controller, through a closed-when-off contact of each of the other two contactors",
           "emergency stop -> drive STO input, no software in between",
           "cabinet, drive, motors and panel frames -> one earth bar; residual current device type B, 300 mA (p.73)", "```", "",
           "The STO input takes the motor's power away but not the voltage inside the drive: before anybody opens the cabinet, the DC "
           "isolator is opened and the drive is left to discharge.", "",
           "## Checks", "", "| Check | Result | Limit | Holds | Source |", "|---|---|---|---|---|"]
    out += [f"| {c['name']} | {c['value']} | {c['limit']} | {'yes' if c['ok'] else 'NO'} | {c['source']} |" for c in d["checks"]]
    out += ["", f"Fifteen of these panels are the most one string can hold; a sixteenth would pass {Drive().dc_max_v:.0f} V on a cold morning. "
            f"Panel values: [335 Wp, 72 cells]({PANEL_SHEET}).", "",
            "## Parts and cost", "", "| Part | Reference | Number | Each | Price |", "|---|---|---|---|---|"]
    out += [f"| {p['part']} | {p['ref'] or '-'} | {p['qty']} | {rs(p['rs'])} | "
            + (f"[listed]({p['source']})" if p["kind"] == "listed" else "our allowance, no quote yet") + " |" for p in d["bom"]]
    out += ["", f"Listed parts {rs(d['bom_listed_rs'])}, allowances {rs(d['bom_allowance_rs'])}, with {d['gst'] * 100:.0f}% GST "
            f"**{rs(d['bom_total_rs'])}**. Prices seen on 24 December 2026. The pump, its borewell, the panels, the mill and the cutter are "
            "taken as already there.", "",
            "## India's draft rule for multi-machine controllers", "",
            "MNRE circulated a draft on 12 August 2026 (313-12/2/2026-S&QC). It is not in force. Where we stand:", "",
            "| It asks for | Where | Met | How |", "|---|---|---|---|"]
    out += [f"| {m['asks']} | {m['where']} | {m['met']} | {m['how']} |" for m in d["mnre"]]
    out += ["", "## Open questions for Schneider", "",
            "1. Which sine or dV/dt filter fits ATV320U40N4C412 at 9.5 A, and what does it cost in India?",
            "2. Is there a test report for conversion and tracking efficiency of the solar version?",
            "3. May three motor configurations be switched many times a day? We plan up to six changes.",
            "4. Is a quote possible for the cabinet: drive, isolator, fuses, surge protection, three contactors, interlock, supply?",
            "", "## Open on our side", "",
            "- Nothing in this cabinet has been switched on yet. The first bench test is one contactor made to fail on purpose.",
            "- The firmware compiles for the ESP32-S3 board on the list. The part that talks to its 4G modem is not written; until then it goes "
            "online over Wi-Fi, for example a 4G router.",
            "- The 24 V supply, the cabinet and the protection are allowances until there is a quote.", ""]
    return "\n".join(out)


def main() -> None:
    d = pack()
    (ROOT / "reports" / "design.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    (ROOT / "docs" / "schneider" / "design-pack.md").write_text(markdown(d))
    for c in d["checks"]:
        print("ok " if c["ok"] else "NO ", c["name"], c["value"], "|", c["limit"])
    print(d["panels"], d["bom_total_rs"])


if __name__ == "__main__":
    main()
