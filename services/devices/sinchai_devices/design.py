"""The electrical design of one shared pump, checked by arithmetic.

Every limit comes from a page of Schneider's Altivar Solar manual (PKR47019.03) or a datasheet, the temperatures from ten
years of hourly weather at Samastipur. `python -m sinchai_devices.design` writes docs/schneider/design-pack.md, step-one.md and
reports/design.json; a test fails when they no longer match the code.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import yaml
from sinchai_schemas.money import inr

from . import commissioning
from .physics import default_pump

ROOT = Path(__file__).resolve().parents[3]
MANUAL = "PKR47019.03"
COPPER_OHM_KM = {2.5: 7.41, 4: 4.61, 6: 3.08, 10: 1.83}  # class 5 copper at 20 degC, IEC 60228 class 2 values
INSULATION_PAPER = "https://www.osti.gov/servlets/purl/1313071"
STO_MANUAL = "NVE50467"  # Schneider's safety functions manual for the ATV320, 04/2019
RELAY_GUIDE = "EIO0000003465"  # user guide of the safety relay XPSUAF, 11/2020
DRIVE_GUIDE = "NVE41295"  # programming manual of the ATV320
MOTOR_BOOK = "https://api.grundfos.com/literature/Grundfosliterature-5269326.pdf"
PANEL_SHEET = "https://communityarchive.victronenergy.com/storage/attachments/sp-series-315-350-p72-data-sheet-v3-0-2018.pdf"
PANEL_550_SHEET = "https://www.tatapowersolar.com/wp-content/themes/tpsolar/assets/pdf/TP540HG10B-(Glass-Glass).pdf"
MACHINE_SWITCH_A = 16  # VCF01GE, thermal current in its box
READY_MIN = 2  # how long a press of the ready button counts; both controllers have it, and a test compares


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


PANEL_550 = Panel(wp=550, voc=49.75, vmp=42.62, isc=13.42, imp=12.90, voc_pct_c=-0.28, pmax_pct_c=-0.37)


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
    start_a: float = 14.3  # p.32, for 60 s


BIGGER = Drive(ref="ATV320U55N4C412", out_a=14.3, start_a=21.5, loss_w=195, air_m3h=60, fuse_a=40)  # the same pages


@dataclass(frozen=True)
class Site:
    coldest_c: float = 5.5  # daylight hours, NASA POWER 2016-2025, Samastipur
    hottest_c: float = 47.4
    cell_rise_c: float = 25  # panel over air in full sun, from NOCT 44 degC
    motor_kw: float = 3.7  # the pump motor of the example: Grundfos MS6000, 50 Hz, data booklet 5269326 p.62
    motor_v: float = 400
    motor_pf: float = 0.78
    plate_a: float = 8.9
    mill_plate_a: float = 8.2  # 5 HP, 415 V, six poles: Marathon SCA3P73A3131GAAD01
    pump_cable_m: float = 40
    machine_cable_m: float = 25
    cable_mm2: float = 4
    fan_m3h: float = 160
    other_heat_w: float = 36  # beside the drive: supply, one coil, safety relay, relays and controller 26, blocking diode 10
    motor_peak_v: float = 850  # between two phases at the pump motor's terminals, the same booklet p.12
    sun_on_cabinet_w: float = 250  # 1000 W/m2 on about 0.5 m2 of a 600 x 800 x 300 mm cabinet, half of it taken in by light grey paint
    roof_lets_through: float = 0.1  # what still reaches it under a shade roof

    @property
    def motor_eff(self) -> float:
        return self.motor_kw * 1000 / (math.sqrt(3) * self.motor_v * self.plate_a * self.motor_pf)


@dataclass(frozen=True)
class Check:
    name: str
    value: str
    limit: str
    ok: bool
    source: str
    own: bool = False  # a rule of ours or a count of parts, and not a limit from somebody's data sheet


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


def cabinet(drive: Drive, site: Site, roof: bool = True) -> tuple[float, float]:
    """Air inside on the hottest day, and the current the drive may still give in it."""
    sun = site.sun_on_cabinet_w * (site.roof_lets_through if roof else 1)
    inside = inside_temp_c(drive.loss_w + site.other_heat_w + sun, site.fan_m3h, site.hottest_c)
    return inside, drive.out_a * (1 - max(inside - drive.full_current_to_c, 0) * drive.derate_pct_per_c / 100)


def largest_plate_a(drive: Drive, site: Site) -> float:
    """The largest full-load current on a motor's plate that this drive can carry all day in the hot cabinet."""
    return math.floor(cabinet(drive, site)[1] * 10) / 10


IS_9283 = "https://law.resource.org/pub/in/bis/S05/is.9283.2013.pdf"
# Motor, its full-load current, where that is printed.
MOTORS = [
    ("Pump: Grundfos MS6000, 3.7 kW, 400 V, for a 150 mm bore", 8.9, "data booklet p.62", "https://api.grundfos.com/literature/Grundfosliterature-5269326.pdf"),
    ("Pump: the most the Indian standard allows a 3.7 kW water-filled motor, 415 V, 150 mm bore", 10.0, "IS 9283:2013, table 3", IS_9283),
    ("Pump: the same for a 100 mm bore", 10.6, "IS 9283:2013, table 2", IS_9283),
    ("Pump: Shakti SML150 (NG) solar motor, 5 HP, wound for 265 V at 60 Hz", 12.8, "leaflet, p.2",
     "https://shaktipumps.com/wp-content/uploads/2025/12/Shakti-solar-motor-Leaflet_-L1_-14-Nov-2025-1-1.pdf"),
    ("Mill: Marathon SCA3P73A3131GAAD01, 5 HP, 415 V, six poles", 8.2, "data sheet, p.1",
     "https://media.marathonelectric.com/images/d120001/medias/docus/624/Article_SCA3P73A3131GAAD01_DataPackAttributes_9.pdf"),
]


def drive_for(plate_a: float, site: Site) -> str:
    return next((d.ref for d in (Drive(), BIGGER) if plate_a <= largest_plate_a(d, site)), "a larger one: ask Schneider")


@dataclass(frozen=True)
class HotNoon:
    """The hottest noon. The panels' voltage is low then, and a drive cannot give a motor more than that voltage over the square
    root of 2. Full load at a lower voltage needs more current, so the motor's own rated current limits the power."""

    volts: float
    full_load_a: float
    motor_a: float
    kw_by_current: float  # at the shaft, with the motor held at its rated current
    kw_by_sun: float  # at the shaft, from what the panels give
    m3h_by_current: float
    m3h_by_sun: float


def hot_noon(panel: Panel, drive: Drive, site: Site, panels: int) -> HotNoon:
    volts = min(string_voltages(panels, panel, site)[1] / math.sqrt(2), site.motor_v)
    kw = lambda v, a: math.sqrt(3) * v * a * site.motor_pf * site.motor_eff / 1000  # noqa: E731
    motor_a = site.plate_a
    hot = 1 + panel.pmax_pct_c / 100 * (site.hottest_c + site.cell_rise_c - 25)
    by_current = kw(volts, motor_a)
    by_sun = min((panels * panel.wp * hot - drive.loss_w) / 1000 * site.motor_eff, site.motor_kw)
    q = lambda p: float(default_pump().flow_for_power(p))  # noqa: E731
    return HotNoon(volts, site.motor_kw / kw(volts, 1), motor_a, by_current, by_sun, q(by_current), q(by_sun))


SUPPLY_SHEET = "Mean Well DDRH-60 data sheet, 31 March 2026"
SUPPLY_STARTS_V, SUPPLY_W, SUPPLY_SHARE = 147, 60, 0.85  # not loaded to the last watt: the cabinet is hot when the sun is strong
LOAD_24V = {"one contactor coil": 5.4, "safety relay": 2.0, "isolated inputs": 1.0, "relays": 2.5, "controller with 4G": 10.0, "water meter": 10.0, "fan": 10.0,
            "insulation monitor": 3.0, "clock chip and keypad": 0.5, "horn, 5 seconds at a start": 5.0}


def peak_v(panels: int, panel: Panel, site: Site) -> tuple[float, float]:
    """How high the voltage between two phases can jump at a motor without a filter: twice the voltage of the string (NVE41295
    p.140), at the hottest noon and on the coldest morning, while the panels work."""
    at = lambda cell_c: panels * panel.vmp * (1 + panel.pmax_pct_c / 100 * (cell_c - 25))  # noqa: E731
    return 2 * at(site.hottest_c + site.cell_rise_c), 2 * at(site.coldest_c)


def checks(panel: Panel | None = None, drive: Drive | None = None, site: Site | None = None, panels: int = 15) -> list[Check]:
    panel, drive, site = panel or Panel(), drive or Drive(), site or Site()
    cold, hot = string_voltages(panels, panel, site)
    noon = hot_noon(panel, drive, site, panels)
    motor_a, most_a = noon.motor_a, largest_plate_a(drive, site)
    parts = bom()["parts"]
    qty = {x["ref"]: x["qty"] for x in parts}
    buttons, blocks = qty.get("XB5AS542N", 0), qty.get("ZBE102N", 0)
    filtered = any(x["part"].startswith("Sine filter") for x in parts)
    peak = peak_v(panels, panel, site)[0]
    inside, left = cabinet(drive, site)
    drop = cable_drop_pct(motor_a, site.pump_cable_m, site.cable_mm2, site.motor_v)
    longest = max(site.pump_cable_m, site.machine_cable_m)
    p = lambda n: f"{MANUAL} p.{n}"  # noqa: E731
    return [
        Check("Highest voltage from the panels, coldest morning", f"{cold:.0f} V", f"at most {drive.dc_max_v:.0f} V", cold <= drive.dc_max_v, p(121)),
        Check("Working voltage, hottest noon", f"{hot:.0f} V", f"at least {drive.dc_min_v:.0f} V", hot >= drive.dc_min_v, p(121)),
        Check("Current from the panels in short circuit", f"{panel.isc * 1.25:.1f} A", f"below the {drive.fuse_a} A gR/gS fuse, which the sun alone must not open",
              panel.isc * 1.25 < drive.fuse_a, p(46)),
        Check("Pump motor current, on the plate of our example", f"{motor_a:.1f} A", f"at most {most_a} A", motor_a <= most_a, f"{MANUAL} p.23, p.32"),
        Check("Mill motor current, on the plate of our example", f"{site.mill_plate_a:.1f} A", f"at most {most_a} A", site.mill_plate_a <= most_a, f"{MANUAL} p.23, p.32"),
        Check("Power at the hottest noon, motor held at its rated current", f"{noon.kw_by_current:.1f} kW at {noon.volts:.0f} V",
              f"at least 90% of the {noon.kw_by_sun:.1f} kW the sun gives then", noon.kw_by_current >= 0.9 * noon.kw_by_sun, "sum below the table"),
        Check("Contactor size for that current", "12 A (LC1D12BD)", f"at least {drive.out_a} A", drive.out_a <= 12, "Schneider TeSys D, AC-3 rating"),
        Check("Closed-when-off contacts on each contactor", "pump 3 (1 built in, 2 on LADN02), mill and cutter 5 (1 built in, 4 on LADN04)",
              "2 to block the others and 1 to report; mill and cutter 1 more for the reset of the safety relay",
              qty.get("LADN02", 0) >= 1 and qty.get("LADN04", 0) >= 2, "Schneider price list, June 2026", own=True),
        Check("24 V supply when the sun comes up", f"on from {SUPPLY_STARTS_V} V", f"before the drive, {drive.dc_min_v:.0f} V", drive.dc_min_v > SUPPLY_STARTS_V, SUPPLY_SHEET),
        Check("Load on the 24 V supply", f"about {sum(LOAD_24V.values()):.0f} W", f"at most {SUPPLY_SHARE * SUPPLY_W:.0f} W, {SUPPLY_SHARE:.0%} of its {SUPPLY_W} W",
              sum(LOAD_24V.values()) <= SUPPLY_SHARE * SUPPLY_W, "our estimate for each part"),
        Check("Air inside the cabinet on the hottest day, under a shade roof", f"{inside:.1f} °C, {left:.1f} A left",
              f"at least the motor's {motor_a:.1f} A", left >= motor_a, p(23)),
        Check("Voltage lost in the pump cable", f"{drop:.1f}%", "at most 3%", drop <= 3, "design rule", own=True),
        Check("Stops at the machines that are fed by hand", f"{qty.get('XALK01', 0)} emergency stops, {qty.get('VCF01GE', 0)} lockable switches",
              "one of each at the mill and at the cutter", min(qty.get("XALK01", 0), qty.get("VCF01GE", 0), qty.get("VZ7", 0), buttons - 1) >= 2, p(84), own=True),
        Check("Second way to stop the mill and the cutter", f"{qty.get('XPSUAF13AP', 0)} safety relay with {qty.get('XB5AA61N', 0)} reset button, {blocks} contacts in {buttons} buttons",
              "one relay, one reset, two contacts in each button", qty.get("XPSUAF13AP", 0) >= 1 and qty.get("XB5AA61N", 0) >= 1 and blocks >= 2 * buttons > 0,
              f"{STO_MANUAL} p.72, {RELAY_GUIDE} p.24", own=True),
        Check("Lockable switch at a machine", f"{MACHINE_SWITCH_A} A (VCF01GE)", f"at least the {drive.start_a} A of a start", drive.start_a <= MACHINE_SWITCH_A, "Schneider price list, June 2026"),
        Check("A press of the ready button counts for", f"{READY_MIN} minutes", "at most 2 minutes: whoever pressed is still there", READY_MIN <= 2, "design rule", own=True),
        Check("Longest motor cable", f"{longest:.0f} m", f"for the drive: output filter needed beyond {drive.filter_beyond_m:.0f} m", longest <= drive.filter_beyond_m, p(73)),
        Check("Voltage peaks at the pump motor", f"up to {peak:.0f} V between two phases without a filter; " + ("a sine filter is in the kit" if filtered else "no sine filter in the kit"),
              f"at most {site.motor_peak_v:.0f} V, so the filter is needed", peak <= site.motor_peak_v or filtered, f"{DRIVE_GUIDE} p.140, Grundfos MS6000 booklet p.12"),
    ]


# What India's draft rule for multi-machine solar controllers asks, and where we stand. "partly" and "no" stay in the
# list: they are questions for Schneider and for the first installation.
MNRE = [
    ("Several outputs, one machine at a time, electrically interlocked", "clause 6, p.10", "yes",
     "Three contactors, one closed at a time: checked by the controller through the auxiliary contacts, and by the wiring of all three coils. Pump and mill also have a mechanical interlock; the chaff cutter's contactor has none"),
    ("No changeover by hand", "Annexure II item 2, p.23", "yes", "The controller switches; the farmer or owner never touches a contactor"),
    ("Its own settings for each machine", "Annexure II item 3, p.23", "yes", "The drive stores three motor configurations and loads the right one before it starts"),
    ("Runs dry: stop and report", "clause 10.3, p.14", "partly",
     "The drive's underload function (ULF), once it is switched on, and a second check in the controller. Both work in the simulation; whether they tell a dry well from weak sun at a real pump is for the bench test"),
    ("Remote monitoring over GSM, hours and litres", "clause 13, p.16", "partly",
     "Readings, energy and litres are sent, and one reading a minute is kept for more than five days without a network. The board's 4G modem is driven by the framework's own PPP support, which is compiled and has never run on a board; Wi-Fi to a 4G router is the other way"),
    ("150% torque for 30 seconds for mills and cutters", "clause 6, p.10", "partly",
     "The drive gives 14.3 A for up to 60 seconds, 150% of its rated current (PKR47019.03 p.32); still to be shown with a loaded mill"),
    ("Voltage slope of 10 V/µs at most, or a clean sine", "clause 7, p.10", "partly",
     "The pump gets a sine filter; which one is the first question for Schneider, below. The mill and the cutter are fed by the drive without one"),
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
    panel, drive, site = Panel(), Drive(), Site()
    noon, longest = hot_noon(panel, drive, site, 15), longest_string(panel, drive, site)
    open_air, open_a = cabinet(drive, site, roof=False)
    in_shade, shade_a = cabinet(drive, site)
    most, most_next = largest_plate_a(drive, site), largest_plate_a(BIGGER, site)
    heat, sun = drive.loss_w + site.other_heat_w, site.sun_on_cabinet_w
    peak_hot, peak_cold = peak_v(15, panel, site)
    filter_pct = 8 * site.plate_a / 15  # Schneider's 15 A sine filter VW3A5402: below 8% at its rated current, data sheet
    out = ["# Design pack: one Altivar Solar drive for a pump, a mill and a chaff cutter", "",
           "For the electrician and the engineer who check the design. Nothing here has been built or tested on hardware yet. "
           "Limits are from Schneider's Altivar Solar ATV320 manual, PKR47019.03 (11/2024); temperatures are the coldest and hottest "
           "daylight hours at Samastipur in ten years (NASA POWER, 2016 to 2025).", "",
           "## Wiring, from sun to motor", "",
           "```", "15 panels in one string (5.03 kWp)",
           "  -> DC isolator (A9N61690) -> 25 A gR/gS fuses -> surge protection -> blocking diode (1200 V, 40 A or more) -> drive ATV320U40N4C412",
           "       |-> 4 A fuse -> 24 V supply DDRH-60-24: contactor coils, safety relay, controller, water meter, insulation monitor, horn, fan (no mains needed)",
           "       |-> insulation monitor between both poles and earth -> its alarm contact -> drive input set as external error",
           "       |-> battery charger, on the DC side, only when the drive is not tracking the sun",
           "drive output -> K1 pump | K2 mill | K3 chaff cutter   (one closed at a time)",
           "drive <- Modbus RTU, isolated RS-485 -> controller (ESP32-S3) -> 4G",
           "K1 -> sine filter -> pump motor",
           "K2 -> lockable switch at the mill (VCF01GE) -> mill motor;  K3 -> lockable switch at the cutter (VCF01GE) -> cutter motor",
           "each coil <- relay <- driver chip ULN2803A <- controller, through a closed-when-off contact of each of the other two contactors",
           "each coil <- also: its own closed-when-on contact in series with the drive's relay R2 (\"drive running\")",
           "take out: the factory's wire bridge between STO and P24 (PKR47019.03 p.62)",
           "stop 1: drive terminal P24 -> stop button on the cabinet -> at the mill -> at the cutter",
           "           -> contact of the mill's switch -> contact of the cutter's switch -> drive STO input, no software in between",
           "           shielded pair, screen earthed, apart from the motor cables",
           "stop 2: safety relay XPSUAF13AP -> S11-S12 through a second contact of all three buttons, S21-S22 through a third one",
           "           its outputs 13-14 and 23-24 -> the 24 V of the coils of K2 and K3, also of the wire that holds them in",
           "           its start input Y1-Y2 <- blue reset button <- the built-in closed-when-off contacts of K2 and K3",
           "24 V -> safety relay 33-34 -> ready button at the mill and the cutter (a press counts for 2 minutes) -> isolated input -> controller",
           "24 V -> closed-when-off contact of each contactor (K1 built in, K2 and K3 on LADN04) -> isolated input (PC817) -> controller",
           "water meter pulses, keypad on the door, clock chip -> controller",
           "horn <- relay <- controller, 5 seconds before the mill or the cutter moves",
           "cabinet, drive, motors and panel frames -> one earth bar; neither pole of the panels is earthed", "```", "",
           "The STO input takes the motor's power away but not the voltage inside the drive: before anybody opens the cabinet, the DC "
           "isolator is opened and the drive is left to discharge.", "",
           f"**A stop within reach of the hands.** The manual asks for an emergency stop within reach of everybody at the machine ({MANUAL} p.84), and the "
           "cabinet can be 25 m away. So the mill and the cutter each have their own red button in a yellow box, within an arm's length of the hopper or the mouth, and a "
           "switch in the motor's cable that takes a padlock. All three buttons and one contact of each switch are in series in the wire to the STO input. **The drive comes with a "
           f"wire bridge between STO and P24 ({MANUAL} p.62). It has to be taken out: with it in, no button and no switch can stop the drive.** "
           "The contact (VZ7, late make) opens before the switch's own poles do, so the drive has let go by then; check that on the part. Before somebody dresses the stones "
           "or clears the knife, they switch off and put their own lock on. While one of the two switches is locked, nothing runs, the pump neither.", "",
           "**Two ways to stop the mill and the cutter.** STO alone is a stop of category 0 with SIL 2 and PL d "
           f"({STO_MANUAL} p.25). The same page says that the machine must not start again by itself when the stop is released, also after the power was away. For that it wants a safety module at a "
           "machine (p.74), and where the supply goes and comes back (p.72). A solar supply does that every evening. So a safety relay (XPSUAF13AP, up to PL e, "
           f"{RELAY_GUIDE} p.24) watches a second and a third contact in each button and cuts the 24 V of the coils of mill and cutter. It gives them back only when somebody presses the blue "
           "reset button, and only if both contactors have really opened. The two ways share only the heads of the buttons: contacts, cables and 24 V are separate. STO takes the current away in less than 10 ms, before the contactor "
           "opens, so the contacts part without load. The [risk assessment](risk.md) says which level each machine needs and what is left to do.", "",
           "- *Every morning* the relay waits for the reset, so the first mill or cutter hour of the day needs somebody who looks at both machines and presses blue, then the ready button. "
           "The ready button gets its 24 V through the relay, so without the reset a press does nothing.",
           "- *After an emergency stop:* pull the button out, look, press blue, then reset the controller at the keypad (0 and #) or by phone, then press ready. The phone alone cannot start a machine.",
           "- *The pump* starts by plan, also in the morning when nobody is there. It hangs in the borewell where no hand gets to it, so it has STO and not the relay. This holds for a submersible "
           "pump only: one with an open shaft or a belt goes behind the relay like the mill. That is our reading of p.74, and question 8 below asks Schneider. If they or the person who signs want the "
           "relay in the STO wire as well, its third contact goes there, and the pump too then needs a press every morning.",
           "- *After fitting* the controllers start neither mill nor cutter before the drive has reported STO once (`stop_not_seen`). That finds a bridge that is still in, but only once. It does not replace the sheet below.", "",
           "A stop is not a brake. STO lets the motor run out by itself, and a pair of stones goes on turning. How long is to be measured at each machine and written beside "
           "the button. The hopper and the mouth need their guards all the same, so that a hand cannot reach the stones or the knife.", "",
           "**Signals to the controller.** The contacts of a contactor need at least 17 V and 5 mA to be sure (data sheet LC1D12BD), and the controller's pins have 3.3 V. So these contacts and the ready "
           "button work at 24 V, and four optocouplers pass them on. Each input should take 10 mA; if the board takes less, put 2.2 kΩ beside it. A broken wire reads as a closed contactor, and then nothing starts.", "",
           "**What drives the relays.** A pin of the controller gives 3.3 V, a relay coil needs 24 V and about half a watt. Between them sits a "
           "ULN2803A: eight transistors that pull a coil to 0 V, with the diodes that take the coil's kick. Five are used: K1, K2, K3, the horn and the charger. The charger's enable input takes only a few milliamperes, so its relay is one with gold contacts. While the "
           "controller starts, its pins float and the chip's own resistors keep every relay off.", "",
           f"**Blocking diode.** The manual asks for one where a load with inertia is slowed down on solar power alone ({MANUAL} p.71, p.135), which a stone mill is. "
           "It keeps the energy of the stones out of the panels. For this drive 1,200 V and 40 A (p.136).", "",
           "**A contactor never opens under load.** If the controller restarts, its relays drop while the motor still turns. So each contactor "
           "holds itself through its built-in closed-when-on contact and the drive's relay R2, which is closed while the drive runs (its factory "
           f"setting, {MANUAL} p.128; 2 A for a coil at 30 V DC, p.60). The drive hears nothing more from the controller, stops the motor on its ramp after "
           "5 seconds, R2 opens, and only then the contactor drops, without current. The interlock contacts stay in series with both paths. It needs "
           "two wires for each contactor, and a surge suppressor on a coil that has none built in (p.60).", "",
           "The drive keeps its inputs, relays and fault settings separately for each of the three motors (NVE41295 p.290), so R2, the "
           "external error and the answer to a silent controller have to be set in all three. The controller writes the last one itself.", "",
           "**First earth fault.** The panel string is not earthed, so a first fault to earth has no way back and a residual current device "
           "sees nothing; the manual's advice of a type B device (p.73) is for drives on an earthed mains. An insulation monitor measures the "
           "resistance between the string and earth instead, which is how unearthed photovoltaic systems are watched "
           f"([OSTI 1313071]({INSULATION_PAPER})). It sees panels, cables and the motor that runs. Its alarm contact goes to an input of the drive that is "
           "assigned as external error (ETF, active low, NVE41295 p.341): the motor stops, the controller reports EPF1, and nothing starts "
           "until somebody has looked. The contact is closed while all is well and opens on a fault, so a cut wire or a monitor without power stops the motor as well. Order a monitor whose relay holds during normal work. Press its test button at every visit. The monitor on "
           "the list has to be rated for at least 778 V DC: ask the supplier.", "",
           "## Checks", "", "Against the limits in the makers' papers:", "", "| Check | Result | Limit | Holds | Source |", "|---|---|---|---|---|"]
    line = lambda c: f"| {c['name']} | {c['value']} | {c['limit']} | {'yes' if c['ok'] else 'NO'} | {c['source']} |"  # noqa: E731
    out += [line(c) for c in d["checks"] if not c["own"]]
    out += ["", "And rules of our own, or parts counted in the list below:", "", "| Check | Result | Rule | Holds | Rests on |", "|---|---|---|---|---|", *(line(c) for c in d["checks"] if c["own"])]
    out += ["", f"Fifteen of these panels are the most one string can hold; a sixteenth would pass {drive.dc_max_v:.0f} V on a cold morning. "
            f"Panel values: [335 Wp, 72 cells]({PANEL_SHEET}).", "",
            f"**The hottest noon** ({site.hottest_c} °C in the shade, the panels at {site.hottest_c + site.cell_rise_c:.0f} °C). The string works at "
            f"{string_voltages(15, panel, site)[1]:.0f} V, and a drive cannot give the motor more than that divided by √2, {noon.volts:.0f} V. A {site.motor_v:.0f} V motor would need "
            f"{noon.full_load_a:.1f} A for its full {site.motor_kw} kW, more than the motor's {noon.motor_a:.1f} A and the drive's {drive.out_a} A. "
            f"So the pump's settings hold the motor at {noon.motor_a:.1f} A: thermal current ITH ({MANUAL} p.101) and current limitation CLI, which is 1.5 times the "
            f"drive's current from the factory (NVE41295 p.138). The motor then gives {noon.kw_by_current:.1f} kW and the pump {noon.m3h_by_current:.0f} m³/h by our pump curve. The sun alone "
            f"would allow {noon.kw_by_sun:.1f} kW and {noon.m3h_by_sun:.0f} m³/h, because hot panels give less, so the low voltage costs "
            f"{100 * (1 - noon.m3h_by_current / noon.m3h_by_sun):.0f}% of the water in that hour and less in every cooler one. The mill and the cutter have their own "
            "settings in the drive: ITH as on their plates, but CLI as it comes, because they need the higher current for a few seconds to start. "
            f"A longer string is not possible: {longest} panels is the limit on a cold morning. A motor wound for a lower voltage gives its full power at this noon too, "
            f"but takes more current for it, so it needs the next size of drive (see below). The sine filter takes a few volts too: Schneider's 15 A filter for larger drives up to 8% at its "
            f"full current (data sheet VW3A5402), which would be about {filter_pct:.0f}% at {site.plate_a} A and as much less power in this hour. That is not in these sums.", "",
            f"**Heat in the cabinet.** The drive gives off {drive.loss_w:.0f} W (p.55) and the rest about {site.other_heat_w:.0f} W. The fan moves {site.fan_m3h:.0f} m³/h, and "
            f"3.1 m³/h carry one watt for each degree. Sun on the cabinet adds about {sun:.0f} W (0.5 m² at 1,000 W/m², half of it taken in by light grey paint): "
            f"{site.hottest_c} + 3.1 × {heat + sun:.0f} / {site.fan_m3h:.0f} = {open_air:.1f} °C, and the drive may then give only {open_a:.1f} A. Under a "
            f"shade roof a tenth of that sun is left: {in_shade:.1f} °C and {shade_a:.1f} A, against the motor's {noon.motor_a:.1f} A. So the roof is on the parts list. "
            "The sine filter is warm too and has its own ventilated box under the same roof.", "",
            f"**Voltage peaks at the motors.** The drive makes its output from pulses as high as the voltage of the panels, and at the end of a long cable a pulse can jump to twice that "
            f"(NVE41295 p.140): {peak_hot:.0f} V at the hottest noon and about {round(peak_cold, -1):,.0f} V on the coldest morning. The windings of a water-filled motor are the most sensitive. The maker of our example "
            f"allows {site.motor_peak_v:.0f} V between two phases, always advises a sine filter, and without one allows no more than 400 V DC even in front of its own converters "
            f"([Grundfos MS6000 booklet]({MOTOR_BOOK}), p.12). So the 40 m of cable are short enough for the drive and not good enough for the motor, and the **sine filter is a fixed part of the kit**. It sits behind "
            "the pump's contactor, so the mill and the cutter do not run through it. Schneider's ATV320 catalogue lists motor chokes only (VW3A4552, DIA2ED2160311EN p.41), which make the pulses less steep and "
            "do not promise 850 V. Its sine filter VW3A5402 is listed for other drives.", "",
            "For the mill and the cutter order motors with insulation made for a drive, and ask the maker how many volts between two phases they take. The drive's own surge limitation (SVL) is switched on for them.", "",
            "## Which motor this drive can carry", "",
            f"Read the full-load current on the motor's plate, at the voltage it is wired for, before anything is ordered. An {drive.ref} carries **up to {most:.1f} A**: "
            f"its {drive.out_a} A ({MANUAL} p.32), less 2% for each degree over {drive.full_current_to_c:.0f} °C in the cabinet (p.23), on the hottest day under the shade roof. "
            f"Up to {most_next:.1f} A, order the next size, **{BIGGER.ref}** ({BIGGER.out_a} A). Above that, ask Schneider. The same holds for the mill's and the cutter's motor: the "
            "largest of the three plates decides.", "",
            "| Motor | Full-load current | Drive | Where it is printed |", "|---|---|---|---|"]
    out += [f"| {name} | {a:.1f} A | {drive_for(a, site)} | [{where}]({url}) |" for name, a, where, url in MOTORS]
    out += ["", "So a 5 HP pump does not always fit the smaller drive. The Indian standard lets such a motor take more than the drive gives, and pumps sold as a "
            "solar set can have a motor wound for a low voltage and a high current. The sums above use the first line. We have not checked that this motor is in stock in India.", "",
            f"With the next size these also change: {BIGGER.fuse_a} A fuses (p.46), motor cable of 10 mm² or more at the drive's terminals (p.57), and contactors LC1D18BL "
            f"(₹9,645 each on the price list) when a plate says more than 12 A. The drive gives off {BIGGER.loss_w:.0f} W and needs {BIGGER.air_m3h:.0f} m³/h (p.55), which the same fan moves. "
            "We have seen no price for this drive in India.", "",
            f"**Starting.** The drive gives {drive.start_a} A for 60 seconds (p.32). For the mill of the example that is {drive.start_a / site.mill_plate_a:.1f} times its plate. Whether it is "
            "enough to start stones with grain between them has to be tried: start the mill empty.", "",
            "## What the 25 A fuse protects, and what not", "",
            f"It protects the drive's input and the cable to it when current comes from somewhere else than this one string: a second string beside it, or a charger that feeds back. "
            f"It does nothing about a short circuit in the panels' own cable. The string gives {panel.isc:.1f} A then, {panel.isc * 1.25:.1f} A in the strongest sun, and a {drive.fuse_a} A fuse never "
            "opens on that. What helps there:", "",
            f"- every cable on the panels' side is sized to carry {panel.isc * 1.25:.1f} A for as long as the sun shines, with double insulation and plus and minus kept apart;",
            "- the DC isolator the manual names for this drive (p.48) is opened by hand;",
            "- the insulation monitor stops the motor at the first fault to earth, before a second one closes a circuit.", "",
            "The fuse does not protect the motors or their cables either. A short circuit behind the drive is seen by the drive, which stops at once. A motor that takes too much is stopped by the drive's "
            "thermal protection, if ITH is set to the plate.", "",
            "## With today's larger panels", "",
            f"New panels are often above 500 W. We worked it out with a [550 W panel]({PANEL_550_SHEET}): {PANEL_550.voc} V open, {PANEL_550.vmp} V and {PANEL_550.imp} A at work.", "",
            "| Panels in the string | Power | Highest, coldest morning | At work, hottest noon | Fits 390 to 778 V |", "|---|---|---|---|---|"]
    for n in (9, 11, 12, 13, 14, 15):
        cold, hot = string_voltages(n, PANEL_550, site)
        out.append(f"| {n} | {n * PANEL_550.wp / 1000:.1f} kWp | {cold:.0f} V | {hot:.0f} V | {'yes' if cold <= drive.dc_max_v and hot >= drive.dc_min_v else 'no'} |")
    cold, hot = string_voltages(9, PANEL_550, site)
    out += ["", f"Nine of them are the 5 kWp of today and give too little voltage: {hot:.0f} V at the hottest noon. **Twelve to fourteen in one string fit**, 6.6 to 7.7 kWp, so the array is a third larger "
            "or more. The drive takes only what its motor needs, and the pump runs longer in the morning and the evening. Thirteen have the voltage of the fifteen small ones, so at the "
            f"hottest noon the motor still gives {hot_noon(PANEL_550, drive, site, 13).kw_by_current:.1f} of its {site.motor_kw} kW, with fourteen {hot_noon(PANEL_550, drive, site, 14).kw_by_current:.1f}. "
            f"The string gives up to {PANEL_550.isc * 1.25:.1f} A then, which the isolator, the cables and the blocking diode have to carry; the {drive.fuse_a} A fuse still stays closed.", "",
            f"The drive also has a low range from {drive.dc_min_extended_v:.0f} V ([Low Voltage Assign] LDCA, p.121). Nine panels would fit it, but at {hot:.0f} V a motor gets {hot / math.sqrt(2):.0f} V: "
            "only for a motor wound for that voltage, with its higher current.", "",
            "## Setting up the drive", "",
            "As it comes from the factory the drive listens to its terminals and not to Modbus, and its own stop for a dry well is switched off. With all motors stopped, set this at the drive's keypad. "
            "In multimotor mode it keeps most settings separately for each motor, so \"each\" means three times.", "", *commissioning.table(), "",
            "Before every start the controller reads the settings marked \"yes\". If one is wrong it starts nothing and reports which one, what it reads and what it needs (`drive_not_set_up`). "
            "The electrician corrects it, resets, and the controller names the next, or starts. The numbers from the plate it cannot check: it does not know the plate.", "",
            "**Autotuning** needs the motor connected: ask for the machine, let the controller close its contactor, press the stop, tune at the keypad, reset. For the pump, the mill and the cutter in turn.", "",
            "**What the controllers cannot read.** The electrician does this in the order given:", "",
            "| Step | Why | Manual |", "|---|---|---|",
            *(f"| {x['do']} | {x['why']} | {x['page']} |" for x in commissioning.steps()), "",
            "**Test sheet for the stops.** Fill it in before the first use, after every work in the cabinet or on the control cable, and once a year. Nobody stands at the hopper or the mouth, and the mill runs "
            "empty. Each line is tried twice. First with the pump running: only the STO input can stop it, so this finds a bridge that is still in. Then with the mill, and for the cutter's button and switch with the "
            "cutter: both ways have to work, and the drive has to say so itself, because the relay alone would also stop the machine.", "",
            "| Press or open | Pump running: motor lets go, drive shows STO | Machine running: motor lets go, drive shows STO | Its contactor drops and stays open until the blue reset | Seconds until the machine stands | Date and signature |",
            "|---|---|---|---|---|---|",
            *(f"| {x['what']} | | | {'' if x['relay'] else 'does not apply'} | | |" for x in commissioning.stop_test()), "",
            "Then three more: switch the panels off and on again, and mill and cutter must not start before the blue reset; hold the blue button down, press a stop button and pull it out again, and the relay must stay off; "
            "take one wire off S12 and then one off S22, and the relay must let go each time.", "",
            "**Who checks the contactors.** Our controller does, through each contactor's own closed-when-off contact: that the old one is open, that the new one has closed within 0.15 s, and that it "
            f"stays closed while the motor runs. This drive cannot do it: it has no output contactor command (OCC) and no feedback for one ({MANUAL} p.96).", "",
            "## Parts and cost", "", "| Part | Reference | Number | Each | Price |", "|---|---|---|---|---|"]
    out += [f"| {p['part']} | {p['ref'] or '-'} | {p['qty']} | {rs(p['rs'])} | "
            + (f"[{p['seen']}]({p['source']})" if p["kind"] == "listed" else "our allowance, no quote yet") + " |" for p in d["bom"]]
    out += ["", "What the larger allowances rest on:", ""]
    out += [f"- {p['part']}: {p['why']}." for p in d["bom"] if p["kind"] == "allowance" and p["rs"] >= 15000]
    out += ["", f"Parts with a price we saw {rs(d['bom_listed_rs'])}, allowances {rs(d['bom_allowance_rs'])}, with {d['gst'] * 100:.0f}% GST "
            f"**{rs(d['bom_total_rs'])}**. Prices seen on 24 and 25 December 2026; nobody has quoted. The price of the drive is one shop's, 60% below the price printed "
            "beside it, so ask for a quote before counting on it. The pump, its borewell, the panels, the mill and the cutter are "
            "taken as already there. The battery charger and its packs are an option and not in this sum; the relay that allows it is.", "",
            "## India's draft rule for multi-machine controllers", "",
            "MNRE circulated a draft on 12 August 2026 (313-12/2/2026-S&QC). It is not in force. Where we stand:", "",
            "| It asks for | Where | Met | How |", "|---|---|---|---|"]
    out += [f"| {m['asks']} | {m['where']} | {m['met']} | {m['how']} |" for m in d["mnre"]]
    out += ["", "## Open questions for Schneider", "",
            "1. Which sine filter fits ATV320U40N4C412 at 9.5 A and 4 kHz, and what does it cost in India? The ATV320 catalogue lists none, the drive's menu has no setting for one, and VW3A5402 (15 A) is "
            "listed for ATV600 and ATV900 only. May this drive use it, and may the pump be tuned through it?",
            "2. Is there a test report for conversion and tracking efficiency of the solar version?",
            "3. May three motor configurations be switched many times a day? We plan up to six changes.",
            "4. Is a quote possible for the cabinet: drive, isolator, fuses, surge protection, three contactors, interlock, supply?",
            "5. Does the underload function (ULT) also count while the drive holds the speed below its reference to follow the sun? The manual asks for a steady speed (p.118). "
            "And does the drive keep these settings for each motor in multimotor mode?",
            "6. The panel string is not earthed. Do the screws of the drive's EMC filter have to come out, as for an IT mains, and which insulation monitor "
            "do you recommend at 778 V DC beside this drive?",
            "7. While the drive follows a weak sun, does it hold the motor at its low speed (LSP) or let it turn slower? Our controller stops the pump after three minutes below 30 Hz in both cases.",
            "8. The mill and the cutter have a safety relay on their contactors, and STO comes straight from the buttons so that the submersible pump can start in the morning by itself. Is that enough for "
            f"{STO_MANUAL} p.72 and p.74, or do you want the relay in the STO wire?",
            "", "## Open on our side", "",
            "- Nothing in this cabinet has been switched on yet. The first bench test is one contactor made to fail on purpose.",
            "- The network has not run on hardware either. The rules of the controller ran in an emulator that has no radio, with the messages on a serial line. "
            "Compiled only: Wi-Fi, the 4G modem of the board on the list (`pio run -e esp32s3`), and TLS to the broker. Before the first use the modem's pins have to be "
            "read from the maker's drawing. If the modem gives trouble, a small 4G router in the cabinet does the same over Wi-Fi.",
            "- The 24 V supply, the cabinet, the insulation monitor and the protection are allowances until there is a quote.",
            "- The circuit that holds a contactor until the motor stands is drawn and not tried.",
            "- How long the mill and the cutter turn after a stop has to be measured, and the guards at the hopper and the mouth are not designed.",
            "- The level of the two stop ways together is a target and not worked out yet: a competent person does that with the makers' numbers, and signs the [risk assessment](risk.md).",
            "- Whether three contacts fit in the yellow housing with the stop button (XALK01) has to be seen on the part.",
            "- With several motors on one drive the manual asks for a temperature sensor on each motor (NVE41295 p.293-294). We have none: the drive's own sum of each motor's heat is lost at every power cut.",
            "- The settings are checked by our controllers on the simulated drive only.",
            "- The keypad does not tell the farmer whether a code was taken: the pump starts when it is their time.", ""]
    return "\n".join(out)


def main() -> None:
    from . import step_one

    d = pack()
    (ROOT / "reports" / "design.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    (ROOT / "docs" / "schneider" / "design-pack.md").write_text(markdown(d))
    (ROOT / "docs" / "schneider" / "step-one.md").write_text(step_one.markdown())
    for c in d["checks"]:
        print("ok " if c["ok"] else "NO ", c["name"], c["value"], "|", c["limit"])
    print(d["panels"], d["bom_total_rs"])


if __name__ == "__main__":
    main()
