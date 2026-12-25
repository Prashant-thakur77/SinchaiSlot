"""The electrician's sheet for step one: our box beside the controller that is on the wall already.

`python -m sinchai_devices.design` writes docs/schneider/step-one.md from the parts list first_kit.yaml and the texts here.
"""

from __future__ import annotations

import yaml

from .design import PANEL_550, ROOT, SUPPLY_STARTS_V, SUPPLY_W, Panel, inr

SHUNT_A, METER_MAX_V = 30, 1000
LOAD_W = {"controller with 4G": 10.0, "water meter": 10.0, "energy meter": 3.0, "relay and isolated inputs": 1.5, "clock chip and keypad": 0.5}

# Asked at the pump before anything is ordered. One wrong answer and the box stays away; the season then runs on the notebook.
BEFORE = [
    ("Which input of the controller stops it from outside: remote stop, float switch, tank full?", "It has one, and its manual or its maker says how it is wired",
     "Without one our relay has nothing to hold"),
    ("What does an open wire at this input mean? Take the bridge out while the pump runs", "**Open means stop.** The pump stands within the time in the manual and stays off for as long as the wire is open",
     "Where open means run, a dead board, a cut wire and a pressed button would all leave the pump running. Change the setting if the controller has one; if not, do not fit the box"),
    ("Does the pump start by itself when the bridge goes back in?", "Yes, within a few minutes and without a key on the controller being pressed", "Otherwise our box can stop it but not start it"),
    ("What is the voltage at this input, and does it belong to the panels' side?", "At most 24 V, with its own ground. Nothing else may be connected to the two wires", "The relay keeps our side apart from it, but the button and the cable carry whatever is there"),
    ("What current flows through the bridge? Put a meter in its place", "Between 3 mA and 2 A", "Below that a contact may not conduct after some months, not even the gold one on our list, and the pump would not start"),
    ("Panels in a string, their voltage with nothing connected, strings side by side", f"At most {METER_MAX_V} V on the coldest morning, and at most {SHUNT_A} A in short circuit with a quarter added for strong sun",
     "The meter, its fuses and the isolator are made for that"),
    ("Is the pump a submersible one?", "Yes, down in the borewell where no hand gets to it", "A pump with an open shaft or a belt counts as a mill: it needs guards, a safety relay and the work of step two"),
    ("Is there a straight piece of pipe that stays full of water?", "Five pipe widths before the meter and three after it, or what the meter's own manual asks, at a low point or in a rising pipe",
     "An electromagnetic meter in a half-empty pipe counts wrongly. Switch on its empty-pipe alarm"),
    ("Is there surge protection and an earth rod at the panels, and does the earth measure well?", "Yes, and the electrician writes the value down", "A surge kills the electronics first. Our box brings no arrester of its own"),
]

# What can go wrong | what is in place | what is left
RISKS = [
    ("Somebody works on the pump, its cable or the controller, and the pump starts by plan or by phone",
     "The isolator in the cable from the panels, with their own padlock on it",
     "Open it, lock it, wait for the time on the controller's label, measure that there is no voltage. **The red button is not enough for this and is no emergency stop**: it only opens an input of another maker's controller, which is no safety function"),
    ("Water comes where nobody wants it, a pipe jumps off, somebody shouts stop",
     "The red button on the box. Its first contact opens the wire at the controller without our software. Its second contact tells our board, and the pump stays off after the button is let go, also after a power cut, until somebody resets it",
     "Staying off is the work of our board, which is ordinary software"),
    ("Our board dies, hangs or loses its supply", "The relay lets go and the pump stands. A board that hangs restarts itself within 30 seconds", "The season goes on with the bridge back in the input and the notebook"),
    ("The relay's contact welds, or the input has been set the wrong way round", "The red button still stops the pump. When it still takes power a minute after the stop, the operator is told (`controller_runs_on`)", "The operator opens the isolator"),
    ("The well runs dry", "Three minutes of power without water stop the pump until somebody has looked. In a sun too weak to tell, it rests after five minutes without water and stops after the third time",
     "Both need the water meter. On a foggy morning the same rule may call somebody for nothing: that is the safe side"),
    ("The wire of the water meter breaks", "The same: power and no pulses, so the pump stops and nothing is billed", ""),
    ("The energy meter goes silent", "After 10 seconds the relay lets go. The pump goes on when the meter answers again", ""),
    (f"Up to {METER_MAX_V} V DC in the box, for as long as the sun shines", "A closed plastic box, two fuses for the meter's voltage wires, one for the supply, glands for the cables, the isolator before all of it",
     "No fuse is pulled and no plug opened under load: direct current draws an arc. Isolator first"),
    ("Somebody else sends the pump a message", "Plans, codes, resets and the time are taken only with the right signature. A stop needs none", ""),
]

# What this site's board has to know. It goes into the board's flash before it leaves the workshop, and the values are written here.
SETTINGS = [
    ("`pumpKw`, `pumpM3h`, `pumpM`", "The pump's plate: motor in kW, water in m³/h and head in metres at 50 Hz", "3.7, 30, 20"),
    ("`litres`", "The water meter: litres for one pulse", "100"),
    ("`oldIdle`", "The energy meter while the pump stands and the sun shines: twice what it shows, in kW, and never less than 0.05", "0.05"),
    ("`oldMeter`, `oldPower`, `oldUnit`, `oldBaud`", "The energy meter's booklet: address, register of the power, its unit in kW, speed", "1, 4100, 0.001, 9600"),
]

TESTS = [
    ("Isolator open and locked", "No voltage at the controller and in the box"),
    ("Pump stands, sun out. Read the energy meter", "... W. More than 50: write twice of it into `oldIdle`, or the board reports a pump that will not stop"),
    ("Pump runs. Press the red button", "The pump stands within ... seconds"),
    ("Turn the button and let it go. Wait five minutes", "**The pump stays off.** The phone shows that the machine is stopped"),
    ("Reset at the keypad (0 and #) with the button pressed, then with the button out", "Refused the first time. The pump starts the second time"),
    ("Pump runs. Take one wire off the board's stop input", "The pump stops and stays off: a broken wire counts as a pressed button"),
    ("Pump runs. Switch off our 24 V", "The pump stands. When the supply is back it goes on by itself, if its farmer still has water to come"),
    ("Pump runs. Pull the relay out of its socket", "The pump stands"),
    ("Pump runs. Pull the plug of the energy meter's data cable", "The pump stands after about 10 seconds"),
    ("Pump runs in good sun. Take off the pulse wire of the water meter", "The pump stops after 3 minutes, and the receipt does not count them"),
    ("Press stop on the operator's phone", "The pump stands and stays off until the reset"),
    ("Fill a tank or drum of known size", "The water meter agrees within 5%"),
    ("Earth rod and box", "... ohm"),
]


def parts() -> dict:
    return yaml.safe_load((ROOT / "docs" / "schneider" / "first_kit.yaml").read_text())


def markdown() -> str:
    k = parts()
    line = lambda p: p["qty"] * p["rs"]  # noqa: E731
    net, listed = sum(map(line, k["parts"])), sum(line(p) for p in k["parts"] if p["kind"] == "listed")
    sun = lambda p: p.isc * 1.25  # noqa: E731
    out = ["# Step one: our box beside the controller on the wall", "",
           "For the electrician who fits it and the engineer who checks it. **Nothing here has run at a real pump yet.** The rules of the box have run as the compiled firmware in an "
           "emulator, with a simulated controller, meter and button beside it. The box adds no second motor and no new drive; that is step two, in the [design pack](design-pack.md).", "",
           "## Before anything is ordered", "", "One no in this table and the box stays away. The season then runs on the notebook, which waters as many fields.", "",
           "| Look at | Fit the box only if | Why |", "|---|---|---|", *[f"| {a} | {b} | {c} |" for a, b, c in BEFORE], "",
           f"The panels' current: one string of our 335 W panels gives {sun(Panel()):.1f} A in the strongest sun, two strings {2 * sun(Panel()):.1f} A, one string of 550 W panels {sun(PANEL_550):.1f} A. All of it is below the shunt's {SHUNT_A} A.", "",
           "## Drawing", "", "```",
           "panels -> isolator 1000 V DC, takes a padlock -> shunt 30 A / 75 mV -> controller on the wall -> pump",
           "             |-> 4 A fuse -> 24 V supply (from the panels) -> board, relay, both meters",
           "             |-> two fuses -> voltage input of the energy meter",
           "shunt -> energy meter -> RS-485 -> board",
           "", "remote-stop input of the controller, two wires:",
           "   wire 1 -> relay contact (closed only while the board says run) -> red button, contact 1 (closed while it is out) -> wire 2",
           "", "24 V -> red button, contact 2 (closed while it is out) -> isolated input -> board, stop input",
           "board, output K1 -> driver chip -> coil of the relay",
           "water meter, pulse contact -> board, water input",
           "keypad and clock chip -> board, I2C wires",
           "box, controller and panel frames -> the same earth rod", "```", "",
           f"The 24 V supply starts at {SUPPLY_STARTS_V} V from the panels. It carries about {sum(LOAD_W.values()):.0f} W ({', '.join(f'{n} {w:g}' for n, w in LOAD_W.items())}; our estimates) of its {SUPPLY_W} W. "
           "Which pins these are, and the board's settings, stands in the [firmware's README](../../services/edge/firmware/README.md).", "",
           "## What can go wrong", "", "| What | What is in place | What is left to do |", "|---|---|---|", *[f"| {a} | {b} | {c} |" for a, b, c in RISKS], "",
           "## What the board has to know about this site", "", "| Setting | Where to read it | Without it the board takes | Value here |", "|---|---|---|---|", *[f"| {a} | {b} | {c} | |" for a, b, c in SETTINGS], "",
           "## Test sheet", "", "Every line once after fitting and once a year, with somebody at the pump. Without all of them the box does not stay on the wall.", "",
           "| Do | Must happen | Seen | Initials |", "|---|---|---|---|", *[f"| {a} | {b} | | |" for a, b in TESTS], "",
           "| Fitted and tested by (licence number) | Pump | Date | Signature |", "|---|---|---|---|", "| | | | |", "",
           "To take the box away, open the isolator, put the bridge back in the controller's input and take out the shunt. That is the old pump again.", "",
           "## Parts", "", f"{inr(net)} without tax, **{inr(net * (1 + k['gst']))} with {k['gst']:.0%} GST**. {inr(listed)} of it are prices we found, {inr(net - listed)} are our estimates. No supplier has quoted yet.", "",
           "| Part | Type | Pieces | Each | Price | Used again in step two | Why |", "|---|---|---|---|---|---|---|",
           *[f"| {p['part']} | {p['ref'] or '-'} | {p['qty']} | {inr(p['rs'])} | {'[' + p['seen'] + '](' + p['source'] + ')' if p['kind'] == 'listed' else 'estimate'} | {'yes' if p['stays'] else 'no'} | {p['why'] or '-'} |" for p in k["parts"]], "",
           "<sub>Written by `make publish` from `first_kit.yaml` and `services/devices/sinchai_devices/step_one.py`.</sub>", ""]
    return "\n".join(out)
