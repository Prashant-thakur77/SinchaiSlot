# Step one: our box beside the controller on the wall

For the electrician who fits it and the engineer who checks it. **Nothing here has run at a real pump yet.** The rules of the box have run as the compiled firmware in an emulator, with a simulated controller, meter and button beside it. The box adds no second motor and no new drive; that is step two, in the [design pack](design-pack.md).

## Before anything is ordered

One no in this table and the box stays away. The season then runs on the notebook, which waters as many fields.

| Look at | Fit the box only if | Why |
|---|---|---|
| Which input of the controller stops it from outside: remote stop, float switch, tank full? | It has one, and its manual or its maker says how it is wired | Without one our relay has nothing to hold |
| What does an open wire at this input mean? Take the bridge out while the pump runs | **Open means stop.** The pump stands within the time in the manual and stays off for as long as the wire is open | Where open means run, a dead board, a cut wire and a pressed button would all leave the pump running. Change the setting if the controller has one; if not, do not fit the box |
| Does the pump start by itself when the bridge goes back in? | Yes, within a few minutes and without a key on the controller being pressed | Otherwise our box can stop it but not start it |
| What is the voltage at this input, and does it belong to the panels' side? | At most 24 V, with its own ground. Nothing else may be connected to the two wires | The relay keeps our side apart from it, but the button and the cable carry whatever is there |
| What current flows through the bridge? Put a meter in its place | Between 3 mA and 2 A | Below that a contact may not conduct after some months, not even the gold one on our list, and the pump would not start |
| Panels in a string, their voltage with nothing connected, strings side by side | At most 1000 V on the coldest morning, and at most 30 A in short circuit with a quarter added for strong sun | The meter, its fuses and the isolator are made for that |
| Is the pump a submersible one? | Yes, down in the borewell where no hand gets to it | A pump with an open shaft or a belt counts as a mill: it needs guards, a safety relay and the work of step two |
| Is there a straight piece of pipe that stays full of water? | Five pipe widths before the meter and three after it, or what the meter's own manual asks, at a low point or in a rising pipe | An electromagnetic meter in a half-empty pipe counts wrongly. Switch on its empty-pipe alarm |
| Is there surge protection and an earth rod at the panels, and does the earth measure well? | Yes, and the electrician writes the value down | A surge kills the electronics first. Our box brings no arrester of its own |

The panels' current: one string of our 335 W panels gives 11.8 A in the strongest sun, two strings 23.7 A, one string of 550 W panels 16.8 A. All of it is below the shunt's 30 A.

## Drawing

```
panels -> isolator 1000 V DC, takes a padlock -> shunt 30 A / 75 mV -> controller on the wall -> pump
             |-> 4 A fuse -> 24 V supply (from the panels) -> board, relay, both meters
             |-> two fuses -> voltage input of the energy meter
shunt -> energy meter -> RS-485 -> board

remote-stop input of the controller, two wires:
   wire 1 -> relay contact (closed only while the board says run) -> red button, contact 1 (closed while it is out) -> wire 2

24 V -> red button, contact 2 (closed while it is out) -> isolated input -> board, stop input
board, output K1 -> driver chip -> coil of the relay
water meter, pulse contact -> board, water input
keypad and clock chip -> board, I2C wires
box, controller and panel frames -> the same earth rod
```

The 24 V supply starts at 147 V from the panels. It carries about 25 W (controller with 4G 10, water meter 10, energy meter 3, relay and isolated inputs 1.5, clock chip and keypad 0.5; our estimates) of its 60 W. Which pins these are, and the board's settings, stands in the [firmware's README](../../services/edge/firmware/README.md).

## What can go wrong

| What | What is in place | What is left to do |
|---|---|---|
| Somebody works on the pump, its cable or the controller, and the pump starts by plan or by phone | The isolator in the cable from the panels, with their own padlock on it | Open it, lock it, wait for the time on the controller's label, measure that there is no voltage. **The red button is not enough for this and is no emergency stop**: it only opens an input of another maker's controller, which is no safety function |
| Water comes where nobody wants it, a pipe jumps off, somebody shouts stop | The red button on the box. Its first contact opens the wire at the controller without our software. Its second contact tells our board, and the pump stays off after the button is let go, also after a power cut, until somebody resets it | Staying off is the work of our board, which is ordinary software |
| Our board dies, hangs or loses its supply | The relay lets go and the pump stands. A board that hangs restarts itself within 30 seconds | The season goes on with the bridge back in the input and the notebook |
| The relay's contact welds, or the input has been set the wrong way round | The red button still stops the pump. When it still takes power a minute after the stop, the operator is told (`controller_runs_on`) | The operator opens the isolator |
| The well runs dry | Three minutes of power without water stop the pump until somebody has looked. In a sun too weak to tell, it rests after five minutes without water and stops after the third time | Both need the water meter. On a foggy morning the same rule may call somebody for nothing: that is the safe side |
| The wire of the water meter breaks | The same: power and no pulses, so the pump stops and nothing is billed |  |
| The energy meter goes silent | After 10 seconds the relay lets go. The pump goes on when the meter answers again |  |
| Up to 1000 V DC in the box, for as long as the sun shines | A closed plastic box, two fuses for the meter's voltage wires, one for the supply, glands for the cables, the isolator before all of it | No fuse is pulled and no plug opened under load: direct current draws an arc. Isolator first |
| Somebody else sends the pump a message | Plans, codes, resets and the time are taken only with the right signature. A stop needs none |  |

## What the board has to know about this site

| Setting | Where to read it | Without it the board takes | Value here |
|---|---|---|---|
| `pumpKw`, `pumpM3h`, `pumpM` | The pump's plate: motor in kW, water in m³/h and head in metres at 50 Hz | 3.7, 30, 20 | |
| `litres` | The water meter: litres for one pulse | 100 | |
| `oldIdle` | The energy meter while the pump stands and the sun shines: twice what it shows, in kW, and never less than 0.05 | 0.05 | |
| `oldMeter`, `oldPower`, `oldUnit`, `oldBaud` | The energy meter's booklet: address, register of the power, its unit in kW, speed | 1, 4100, 0.001, 9600 | |

## Test sheet

Every line once after fitting and once a year, with somebody at the pump. Without all of them the box does not stay on the wall.

| Do | Must happen | Seen | Initials |
|---|---|---|---|
| Isolator open and locked | No voltage at the controller and in the box | | |
| Pump stands, sun out. Read the energy meter | ... W. More than 50: write twice of it into `oldIdle`, or the board reports a pump that will not stop | | |
| Pump runs. Press the red button | The pump stands within ... seconds | | |
| Turn the button and let it go. Wait five minutes | **The pump stays off.** The phone shows that the machine is stopped | | |
| Reset at the keypad (0 and #) with the button pressed, then with the button out | Refused the first time. The pump starts the second time | | |
| Pump runs. Take one wire off the board's stop input | The pump stops and stays off: a broken wire counts as a pressed button | | |
| Pump runs. Switch off our 24 V | The pump stands. When the supply is back it goes on by itself, if its farmer still has water to come | | |
| Pump runs. Pull the relay out of its socket | The pump stands | | |
| Pump runs. Pull the plug of the energy meter's data cable | The pump stands after about 10 seconds | | |
| Pump runs in good sun. Take off the pulse wire of the water meter | The pump stops after 3 minutes, and the receipt does not count them | | |
| Press stop on the operator's phone | The pump stands and stays off until the reset | | |
| Fill a tank or drum of known size | The water meter agrees within 5% | | |
| Earth rod and box | ... ohm | | |

| Fitted and tested by (licence number) | Pump | Date | Signature |
|---|---|---|---|
| | | | |

To take the box away, open the isolator, put the bridge back in the controller's input and take out the shunt. That is the old pump again.

## Parts

₹51,026 without tax, **₹60,210 with 18% GST**. ₹25,038 of it are prices we found, ₹25,988 are our estimates. No supplier has quoted yet.

| Part | Type | Pieces | Each | Price | Used again in step two | Why |
|---|---|---|---|---|---|---|
| Our box (ESP32-S3 board with 4G and isolated RS-485) | gateway board | 1 | ₹4,500 | [seller's page](https://www.indiamart.com/proddetail/vajravolt-ai-iot-gateway-board-4g-lte-gps-based-on-esp32-s3-quectel-ec200u-rs485-ethernet-2855338467555.html) | yes | Runs our firmware: the paid plan, the stop rules, the receipts |
| Water meter DN80 electromagnetic | EMF DN80 | 1 | ₹16,500 | [seller's page](https://www.indiamart.com/proddetail/electromagnetic-flowmeter-2849911943097.html) | yes | Farmers pay by the cubic metre, so water is measured and not guessed |
| DC energy meter 1000 V with Modbus | RISH DC2111 MOD | 1 | ₹4,688 | estimate | no | In the cable from the panels: shows whether the pump really runs, and a dry well. Its maker publishes the registers (DMAN-00IM-1669 p. 8, power at 4X 0x1004) and it takes 24 V (DMAN-00IM-1668 p. 25). No price found; a meter of the same class, Elmeasure EDC2150, is on sale for this much |
| Shunt 30 A, 75 mV, on a base | - | 1 | ₹250 | [seller's page](https://m.indiamart.com/impcat/dc-shunts.html) | no | The energy meter measures the current over it. Two strings of 335 W panels give 23.7 A in the strongest sun. The meter has to be set to 30 A |
| 24 V supply from the panels (150 to 1500 V DC) with 4 A fuse | DDRH-60-24 | 1 | ₹8,000 | estimate | yes | Controller, relay and both meters. There is no mains at the pump |
| Relay 24 V DC with gold contacts and socket | RXM4GB2BD + RXZE2M114M | 1 | ₹1,500 | estimate | yes | Its contact sits in the remote-stop input of the controller on the wall, where only a few milliamperes flow. This contact is made for that, from 3 mA at 5 V (data sheet RXM4GB2BD); the ordinary one wants 100 mA. The socket is 421 on the price list, for the relay we found no Indian price. Open has to mean stop there, so that a dead board stops the pump; where it does not, the box is not fitted |
| Red stop button, stays in until it is turned | XB5AS542N | 1 | ₹476 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) | yes | On the box, with a label that says STOP PUMP and without a yellow plate. The part is sold as an emergency button, and **here it is none**: it only opens an input of another maker's controller. Its first contact is in the wire of the relay, so that controller stops without our software. Before anybody touches the pump or its cable, the isolator below is opened and locked |
| Contact block 1NC, the second contact of that button | ZBE102N | 1 | ₹166 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) | yes | Tells our controller that the button was pressed, so the pump stays off after it is let go, until somebody resets it |
| Four isolated inputs for 24 V signals | PC817 module | 1 | ₹176 | [shop price](https://www.dnatechindia.com/pc817-4-channel-optocoupler-isolation-module-buy-in-india.html) | yes | Between that contact at 24 V and the controller's pin at 3.3 V. A broken wire reads as pressed |
| Isolator for 1000 V DC, 32 A, 4 poles, in its own IP66 box, takes a padlock | - | 1 | ₹4,500 | estimate | no | In the cable from the panels, before the controller on the wall. Whoever works on the pump, its cable or the box opens it and hangs a lock on it. Imported ones are on sale for about 4,000; ask for one that takes a padlock |
| Relay driver with 8 outputs | ULN2803APG | 1 | ₹44 | [shop price](https://www.dnatechindia.com/uln2803apg-8-darlington-transistor-arrays-ic-dip-18-package-buy-in-india.html) | yes | The controller's pins give 3.3 V, the relay coil needs 24 V |
| Keypad with 16 keys | 4x4 membrane | 1 | ₹55 | [seller's page](https://m.indiamart.com/proddetail/4x4-membrane-switch-matrix-keypad-22559965512.html) | yes | A farmer types the 9-digit code when there is no network |
| Port chip for the keypad | PCF8574T module | 1 | ₹121 | [shop price](https://www.dnatechindia.com/modules/pcf8574t-i2c-io-extension-board-module-buy-in-india.html) | yes | The controller has too few free pins for sixteen keys |
| Clock chip with battery | DS3231 module | 1 | ₹350 | [seller's page](https://m.indiamart.com/proddetail/ds3231-rtc-module-precise-real-time-clock-22328039191.html) | yes | The controller knows the time at sunrise without a network |
| Weatherproof box 344 x 289 x 117 mm | polycarbonate IP65 | 1 | ₹2,400 | [seller's page](https://m.indiamart.com/corporatecontrolsystems/electronic-enclosures.html) | no | Beside the controller on the wall. Nothing in it gets warm, so it needs no fan |
| Two fuses for 1000 V DC in holders | - | 1 | ₹800 | estimate | no | For the voltage input of the energy meter |
| Cable glands and earthing | - | 1 | ₹2,500 | estimate | no | - |
| Fitting and commissioning | - | 1 | ₹4,000 | estimate | no | Two people, one day |

<sub>Written by `make publish` from `first_kit.yaml` and `services/devices/sinchai_devices/step_one.py`.</sub>
