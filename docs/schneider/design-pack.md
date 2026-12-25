# Design pack: one Altivar Solar drive for a pump, a mill and a chaff cutter

For the electrician and the engineer who check the design. Nothing here has been built or tested on hardware yet. Limits are from Schneider's Altivar Solar ATV320 manual, PKR47019.03 (11/2024); temperatures are the coldest and hottest daylight hours at Samastipur in ten years (NASA POWER, 2016 to 2025).

## Wiring, from sun to motor

```
15 panels in one string (5.03 kWp)
  -> DC isolator (A9N61690) -> 25 A gR/gS fuses -> surge protection -> blocking diode (1200 V, 40 A or more) -> drive ATV320U40N4C412
       |-> 4 A fuse -> 24 V supply DDRH-60-24: contactor coils, safety relay, controller, water meter, insulation monitor, horn, fan (no mains needed)
       |-> insulation monitor between both poles and earth -> its alarm contact -> drive input set as external error
       |-> battery charger, on the DC side, only when the drive is not tracking the sun
drive output -> K1 pump | K2 mill | K3 chaff cutter   (one closed at a time)
drive <- Modbus RTU, isolated RS-485 -> controller (ESP32-S3) -> 4G
K1 -> sine filter -> pump motor
K2 -> lockable switch at the mill (VCF01GE) -> mill motor;  K3 -> lockable switch at the cutter (VCF01GE) -> cutter motor
each coil <- relay <- driver chip ULN2803A <- controller, through a closed-when-off contact of each of the other two contactors
each coil <- also: its own closed-when-on contact in series with the drive's relay R2 ("drive running")
take out: the factory's wire bridge between STO and P24 (PKR47019.03 p.62)
stop 1: drive terminal P24 -> stop button on the cabinet -> at the mill -> at the cutter
           -> contact of the mill's switch -> contact of the cutter's switch -> drive STO input, no software in between
           shielded pair, screen earthed, apart from the motor cables
stop 2: safety relay XPSUAF13AP -> S11-S12 through a second contact of all three buttons, S21-S22 through a third one
           its outputs 13-14 and 23-24 -> the 24 V of the coils of K2 and K3, also of the wire that holds them in
           its start input Y1-Y2 <- blue reset button <- the built-in closed-when-off contacts of K2 and K3
24 V -> safety relay 33-34 -> ready button at the mill and the cutter (a press counts for 2 minutes) -> isolated input -> controller
24 V -> closed-when-off contact of each contactor (K1 built in, K2 and K3 on LADN04) -> isolated input (PC817) -> controller
water meter pulses, keypad on the door, clock chip -> controller
horn <- relay <- controller, 5 seconds before the mill or the cutter moves
cabinet, drive, motors and panel frames -> one earth bar; neither pole of the panels is earthed
```

The STO input takes the motor's power away but not the voltage inside the drive: before anybody opens the cabinet, the DC isolator is opened and the drive is left to discharge.

**A stop within reach of the hands.** The manual asks for an emergency stop within reach of everybody at the machine (PKR47019.03 p.84), and the cabinet can be 25 m away. So the mill and the cutter each have their own red button in a yellow box, within an arm's length of the hopper or the mouth, and a switch in the motor's cable that takes a padlock. All three buttons and one contact of each switch are in series in the wire to the STO input. **The drive comes with a wire bridge between STO and P24 (PKR47019.03 p.62). It has to be taken out: with it in, no button and no switch can stop the drive.** The contact (VZ7, late make) opens before the switch's own poles do, so the drive has let go by then; check that on the part. Before somebody dresses the stones or clears the knife, they switch off and put their own lock on. While one of the two switches is locked, nothing runs, the pump neither.

**Two ways to stop the mill and the cutter.** STO alone is a stop of category 0 with SIL 2 and PL d (NVE50467 p.25). The same page says that the machine must not start again by itself when the stop is released, also after the power was away. For that it wants a safety module at a machine (p.74), and where the supply goes and comes back (p.72). A solar supply does that every evening. So a safety relay (XPSUAF13AP, up to PL e, EIO0000003465 p.24) watches a second and a third contact in each button and cuts the 24 V of the coils of mill and cutter. It gives them back only when somebody presses the blue reset button, and only if both contactors have really opened. The two ways share only the heads of the buttons: contacts, cables and 24 V are separate. STO takes the current away in less than 10 ms, before the contactor opens, so the contacts part without load. The [risk assessment](risk.md) says which level each machine needs and what is left to do.

- *Every morning* the relay waits for the reset, so the first mill or cutter hour of the day needs somebody who looks at both machines and presses blue, then the ready button. The ready button gets its 24 V through the relay, so without the reset a press does nothing.
- *After an emergency stop:* pull the button out, look, press blue, then reset the controller at the keypad (0 and #) or by phone, then press ready. The phone alone cannot start a machine.
- *The pump* starts by plan, also in the morning when nobody is there. It hangs in the borewell where no hand gets to it, so it has STO and not the relay. This holds for a submersible pump only: one with an open shaft or a belt goes behind the relay like the mill. That is our reading of p.74, and question 8 below asks Schneider. If they or the person who signs want the relay in the STO wire as well, its third contact goes there, and the pump too then needs a press every morning.
- *After fitting* the controllers start neither mill nor cutter before the drive has reported STO once (`stop_not_seen`). That finds a bridge that is still in, but only once. It does not replace the sheet below.

A stop is not a brake. STO lets the motor run out by itself, and a pair of stones goes on turning. How long is to be measured at each machine and written beside the button. The hopper and the mouth need their guards all the same, so that a hand cannot reach the stones or the knife.

**Signals to the controller.** The contacts of a contactor need at least 17 V and 5 mA to be sure (data sheet LC1D12BD), and the controller's pins have 3.3 V. So these contacts and the ready button work at 24 V, and four optocouplers pass them on. Each input should take 10 mA; if the board takes less, put 2.2 kΩ beside it. A broken wire reads as a closed contactor, and then nothing starts.

**What drives the relays.** A pin of the controller gives 3.3 V, a relay coil needs 24 V and about half a watt. Between them sits a ULN2803A: eight transistors that pull a coil to 0 V, with the diodes that take the coil's kick. Five are used: K1, K2, K3, the horn and the charger. The charger's enable input takes only a few milliamperes, so its relay is one with gold contacts. While the controller starts, its pins float and the chip's own resistors keep every relay off.

**Blocking diode.** The manual asks for one where a load with inertia is slowed down on solar power alone (PKR47019.03 p.71, p.135), which a stone mill is. It keeps the energy of the stones out of the panels. For this drive 1,200 V and 40 A (p.136).

**A contactor never opens under load.** If the controller restarts, its relays drop while the motor still turns. So each contactor holds itself through its built-in closed-when-on contact and the drive's relay R2, which is closed while the drive runs (its factory setting, PKR47019.03 p.128; 2 A for a coil at 30 V DC, p.60). The drive hears nothing more from the controller, stops the motor on its ramp after 5 seconds, R2 opens, and only then the contactor drops, without current. The interlock contacts stay in series with both paths. It needs two wires for each contactor, and a surge suppressor on a coil that has none built in (p.60).

The drive keeps its inputs, relays and fault settings separately for each of the three motors (NVE41295 p.290), so R2, the external error and the answer to a silent controller have to be set in all three. The controller writes the last one itself.

**First earth fault.** The panel string is not earthed, so a first fault to earth has no way back and a residual current device sees nothing; the manual's advice of a type B device (p.73) is for drives on an earthed mains. An insulation monitor measures the resistance between the string and earth instead, which is how unearthed photovoltaic systems are watched ([OSTI 1313071](https://www.osti.gov/servlets/purl/1313071)). It sees panels, cables and the motor that runs. Its alarm contact goes to an input of the drive that is assigned as external error (ETF, active low, NVE41295 p.341): the motor stops, the controller reports EPF1, and nothing starts until somebody has looked. The contact is closed while all is well and opens on a fault, so a cut wire or a monitor without power stops the motor as well. Order a monitor whose relay holds during normal work. Press its test button at every visit. The monitor on the list has to be rated for at least 778 V DC: ask the supplier.

## Checks

Against the limits in the makers' papers:

| Check | Result | Limit | Holds | Source |
|---|---|---|---|---|
| Highest voltage from the panels, coldest morning | 753 V | at most 778 V | yes | PKR47019.03 p.121 |
| Working voltage, hottest noon | 454 V | at least 390 V | yes | PKR47019.03 p.121 |
| Current from the panels in short circuit | 11.8 A | below the 25 A gR/gS fuse, which the sun alone must not open | yes | PKR47019.03 p.46 |
| Pump motor current, on the plate of our example | 8.9 A | at most 9.3 A | yes | PKR47019.03 p.23, p.32 |
| Mill motor current, on the plate of our example | 8.2 A | at most 9.3 A | yes | PKR47019.03 p.23, p.32 |
| Power at the hottest noon, motor held at its rated current | 3.0 kW at 321 V | at least 90% of the 3.0 kW the sun gives then | yes | sum below the table |
| Contactor size for that current | 12 A (LC1D12BD) | at least 9.5 A | yes | Schneider TeSys D, AC-3 rating |
| 24 V supply when the sun comes up | on from 147 V | before the drive, 390 V | yes | Mean Well DDRH-60 data sheet, 31 March 2026 |
| Load on the 24 V supply | about 49 W | at most 51 W, 85% of its 60 W | yes | our estimate for each part |
| Air inside the cabinet on the hottest day, under a shade roof | 50.7 °C, 9.4 A left | at least the motor's 8.9 A | yes | PKR47019.03 p.23 |
| Lockable switch at a machine | 16 A (VCF01GE) | at least the 14.3 A of a start | yes | Schneider price list, June 2026 |
| Longest motor cable | 40 m | for the drive: output filter needed beyond 50 m | yes | PKR47019.03 p.73 |
| Voltage peaks at the pump motor | up to 908 V between two phases without a filter; a sine filter is in the kit | at most 850 V, so the filter is needed | yes | NVE41295 p.140, Grundfos MS6000 booklet p.12 |

And rules of our own, or parts counted in the list below:

| Check | Result | Rule | Holds | Rests on |
|---|---|---|---|---|
| Closed-when-off contacts on each contactor | pump 3 (1 built in, 2 on LADN02), mill and cutter 5 (1 built in, 4 on LADN04) | 2 to block the others and 1 to report; mill and cutter 1 more for the reset of the safety relay | yes | Schneider price list, June 2026 |
| Voltage lost in the pump cable | 0.6% | at most 3% | yes | design rule |
| Stops at the machines that are fed by hand | 2 emergency stops, 2 lockable switches | one of each at the mill and at the cutter | yes | PKR47019.03 p.84 |
| Second way to stop the mill and the cutter | 1 safety relay with 1 reset button, 6 contacts in 3 buttons | one relay, one reset, two contacts in each button | yes | NVE50467 p.72, EIO0000003465 p.24 |
| A press of the ready button counts for | 2 minutes | at most 2 minutes: whoever pressed is still there | yes | design rule |

Fifteen of these panels are the most one string can hold; a sixteenth would pass 778 V on a cold morning. Panel values: [335 Wp, 72 cells](https://communityarchive.victronenergy.com/storage/attachments/sp-series-315-350-p72-data-sheet-v3-0-2018.pdf).

**The hottest noon** (47.4 °C in the shade, the panels at 72 °C). The string works at 454 V, and a drive cannot give the motor more than that divided by √2, 321 V. A 400 V motor would need 11.1 A for its full 3.7 kW, more than the motor's 8.9 A and the drive's 9.5 A. So the pump's settings hold the motor at 8.9 A: thermal current ITH (PKR47019.03 p.101) and current limitation CLI, which is 1.5 times the drive's current from the factory (NVE41295 p.138). The motor then gives 3.0 kW and the pump 26 m³/h by our pump curve. The sun alone would allow 3.0 kW and 26 m³/h, because hot panels give less, so the low voltage costs 1% of the water in that hour and less in every cooler one. The mill and the cutter have their own settings in the drive: ITH as on their plates, but CLI as it comes, because they need the higher current for a few seconds to start. A longer string is not possible: 15 panels is the limit on a cold morning. A motor wound for a lower voltage gives its full power at this noon too, but takes more current for it, so it needs the next size of drive (see below). The sine filter takes a few volts too: Schneider's 15 A filter for larger drives up to 8% at its full current (data sheet VW3A5402), which would be about 5% at 8.9 A and as much less power in this hour. That is not in these sums.

**Heat in the cabinet.** The drive gives off 111 W (p.55) and the rest about 36 W. The fan moves 160 m³/h, and 3.1 m³/h carry one watt for each degree. Sun on the cabinet adds about 250 W (0.5 m² at 1,000 W/m², half of it taken in by light grey paint): 47.4 + 3.1 × 397 / 160 = 55.1 °C, and the drive may then give only 8.5 A. Under a shade roof a tenth of that sun is left: 50.7 °C and 9.4 A, against the motor's 8.9 A. So the roof is on the parts list. The sine filter is warm too and has its own ventilated box under the same roof.

**Voltage peaks at the motors.** The drive makes its output from pulses as high as the voltage of the panels, and at the end of a long cable a pulse can jump to twice that (NVE41295 p.140): 908 V at the hottest noon and about 1,230 V on the coldest morning. The windings of a water-filled motor are the most sensitive. The maker of our example allows 850 V between two phases, always advises a sine filter, and without one allows no more than 400 V DC even in front of its own converters ([Grundfos MS6000 booklet](https://api.grundfos.com/literature/Grundfosliterature-5269326.pdf), p.12). So the 40 m of cable are short enough for the drive and not good enough for the motor, and the **sine filter is a fixed part of the kit**. It sits behind the pump's contactor, so the mill and the cutter do not run through it. Schneider's ATV320 catalogue lists motor chokes only (VW3A4552, DIA2ED2160311EN p.41), which make the pulses less steep and do not promise 850 V. Its sine filter VW3A5402 is listed for other drives.

For the mill and the cutter order motors with insulation made for a drive, and ask the maker how many volts between two phases they take. The drive's own surge limitation (SVL) is switched on for them.

## Which motor this drive can carry

Read the full-load current on the motor's plate, at the voltage it is wired for, before anything is ordered. An ATV320U40N4C412 carries **up to 9.3 A**: its 9.5 A (PKR47019.03 p.32), less 2% for each degree over 50 °C in the cabinet (p.23), on the hottest day under the shade roof. Up to 13.6 A, order the next size, **ATV320U55N4C412** (14.3 A). Above that, ask Schneider. The same holds for the mill's and the cutter's motor: the largest of the three plates decides.

| Motor | Full-load current | Drive | Where it is printed |
|---|---|---|---|
| Pump: Grundfos MS6000, 3.7 kW, 400 V, for a 150 mm bore | 8.9 A | ATV320U40N4C412 | [data booklet p.62](https://api.grundfos.com/literature/Grundfosliterature-5269326.pdf) |
| Pump: the most the Indian standard allows a 3.7 kW water-filled motor, 415 V, 150 mm bore | 10.0 A | ATV320U55N4C412 | [IS 9283:2013, table 3](https://law.resource.org/pub/in/bis/S05/is.9283.2013.pdf) |
| Pump: the same for a 100 mm bore | 10.6 A | ATV320U55N4C412 | [IS 9283:2013, table 2](https://law.resource.org/pub/in/bis/S05/is.9283.2013.pdf) |
| Pump: Shakti SML150 (NG) solar motor, 5 HP, wound for 265 V at 60 Hz | 12.8 A | ATV320U55N4C412 | [leaflet, p.2](https://shaktipumps.com/wp-content/uploads/2025/12/Shakti-solar-motor-Leaflet_-L1_-14-Nov-2025-1-1.pdf) |
| Mill: Marathon SCA3P73A3131GAAD01, 5 HP, 415 V, six poles | 8.2 A | ATV320U40N4C412 | [data sheet, p.1](https://media.marathonelectric.com/images/d120001/medias/docus/624/Article_SCA3P73A3131GAAD01_DataPackAttributes_9.pdf) |

So a 5 HP pump does not always fit the smaller drive. The Indian standard lets such a motor take more than the drive gives, and pumps sold as a solar set can have a motor wound for a low voltage and a high current. The sums above use the first line. We have not checked that this motor is in stock in India.

With the next size these also change: 40 A fuses (p.46), motor cable of 10 mm² or more at the drive's terminals (p.57), and contactors LC1D18BL (₹9,645 each on the price list) when a plate says more than 12 A. The drive gives off 195 W and needs 60 m³/h (p.55), which the same fan moves. We have seen no price for this drive in India.

**Starting.** The drive gives 14.3 A for 60 seconds (p.32). For the mill of the example that is 1.7 times its plate. Whether it is enough to start stones with grain between them has to be tried: start the mill empty.

## What the 25 A fuse protects, and what not

It protects the drive's input and the cable to it when current comes from somewhere else than this one string: a second string beside it, or a charger that feeds back. It does nothing about a short circuit in the panels' own cable. The string gives 9.5 A then, 11.8 A in the strongest sun, and a 25 A fuse never opens on that. What helps there:

- every cable on the panels' side is sized to carry 11.8 A for as long as the sun shines, with double insulation and plus and minus kept apart;
- the DC isolator the manual names for this drive (p.48) is opened by hand;
- the insulation monitor stops the motor at the first fault to earth, before a second one closes a circuit.

The fuse does not protect the motors or their cables either. A short circuit behind the drive is seen by the drive, which stops at once. A motor that takes too much is stopped by the drive's thermal protection, if ITH is set to the plate.

## With today's larger panels

New panels are often above 500 W. We worked it out with a [550 W panel](https://www.tatapowersolar.com/wp-content/themes/tpsolar/assets/pdf/TP540HG10B-(Glass-Glass).pdf): 49.75 V open, 42.62 V and 12.9 A at work.

| Panels in the string | Power | Highest, coldest morning | At work, hottest noon | Fits 390 to 778 V |
|---|---|---|---|---|
| 9 | 5.0 kWp | 472 V | 316 V | no |
| 11 | 6.0 kWp | 577 V | 387 V | no |
| 12 | 6.6 kWp | 630 V | 422 V | yes |
| 13 | 7.2 kWp | 682 V | 457 V | yes |
| 14 | 7.7 kWp | 735 V | 492 V | yes |
| 15 | 8.2 kWp | 787 V | 527 V | no |

Nine of them are the 5 kWp of today and give too little voltage: 316 V at the hottest noon. **Twelve to fourteen in one string fit**, 6.6 to 7.7 kWp, so the array is a third larger or more. The drive takes only what its motor needs, and the pump runs longer in the morning and the evening. Thirteen have the voltage of the fifteen small ones, so at the hottest noon the motor still gives 3.0 of its 3.7 kW, with fourteen 3.2. The string gives up to 16.8 A then, which the isolator, the cables and the blocking diode have to carry; the 25 A fuse still stays closed.

The drive also has a low range from 280 V ([Low Voltage Assign] LDCA, p.121). Nine panels would fit it, but at 316 V a motor gets 224 V: only for a motor wound for that voltage, with its higher current.

## Setting up the drive

As it comes from the factory the drive listens to its terminals and not to Modbus, and its own stop for a dry well is switched off. With all motors stopped, set this at the drive's keypad. In multimotor mode it keeps most settings separately for each motor, so "each" means three times.

| Setting | Register | For | Set it to | From the factory | Why | Manual | Checked before a start |
|---|---|---|---|---|---|---|---|
| Modbus address (ADD) | 6001 | drive | 1 | OFF | Without it the drive answers nothing. Takes effect when the drive is switched on again | NVE41308 p.32, p.60 | no |
| Command switching (CCS) | 8421 | each | CD1 | DI4 | Otherwise input DI4 decides who commands the drive. Set it before CHCF, after that the menu is gone | PKR47019 p.96, NVE41295 p.189 | no |
| Profile (CHCF) | 8401 | each | Not separate (SIM) | Separate (SEP) | Commands then come from where the speed comes from | PKR47019 p.96, NVE41295 p.183, p.189 | yes |
| Reference channel 1 (FR1) | 8413 | each | Modbus (MDB) | AI1 | Speed, and with CHCF = SIM also run and stop, come from the controller | NVE41295 p.183 | yes |
| Reference switching (RFC) | 8411 | each | Channel 1 (FR1) | DI4 | No input can take the drive away from the controller | PKR47019 p.96, NVE41295 p.190 | yes |
| Multimotors (CHM) | 8025 | drive | Yes | No | Three motors, each with its own settings | NVE41295 p.290, p.294 | yes, with contactors |
| 2 configurations (CNF1) | 8021 | drive | C112 | No | Bit 12 of the control word chooses the mill | NVE41295 p.292, p.294 | yes, with contactors |
| 3 configurations (CNF2) | 8022 | drive | C113 | No | Bit 13 chooses the cutter | NVE41295 p.292, p.294 | yes, with contactors |
| Output phase loss (OPL) | 9611 | each | No error triggered (OAC) | Yes | The manual asks for it with a contactor behind the drive. The drive then no longer reports a motor that is cut off, so the controller watches the contactor | PKR47019 p.173, NVE41295 p.336 | yes, with contactors |
| Relay R2 (R2) | 5002 | each | Drive running (RUN) | Drive running (RUN) | Holds a contactor in until its motor stands | PKR47019 p.128 | yes, with contactors |
| External error (ETF) | 7131 | each | DI2 | No | The insulation monitor stops the motor (EPF1). Any free input will do; DI2 has no other use on the solar drive | NVE41295 p.341 | yes |
| External error condition (LET) | 7090 | each | Active low (LO) | Active high (HIG) | The monitor's contact is closed while all is well and opens on a fault. A cut wire and a monitor without power then stop the motor too | NVE41295 p.341 | yes |
| Response to it (EPL) | 7006 | each | Freewheel stop (YES) | Freewheel stop (YES) | Ignoring it would keep a motor with an earth fault running | NVE41295 p.341 | yes |
| Automatic fault reset (ATR) | 7122 | each | No | No | The drive must not clear a fault and start by itself: a person looks first | NVE41295 p.329 | yes |
| Automatic DC injection (ADC) | 10401 | each | No | Yes | From the factory the drive sends 0.7 times its rated current through the motor for half a second after it has come to 0 Hz. A contactor that opens in that moment draws an arc | NVE41295 p.220-221 | yes, with contactors |
| Motor law (CTT) | 9607 | pump | Energy saving (NLD) or V/F Quad. (UFQ) | Energy saving (NLD) | Enough for a pump. Choose it first: a change afterwards clears the motor data's tuning | PKR47019 p.96, NVE41295 p.121-122 | yes |
| Motor law (CTT) | 9607 | mill and cutter | SVC V (VVC) | Energy saving (NLD) | Torque at low speed, for a stone or a knife that has to be started | NVE41295 p.121-122 | yes |
| Motor voltage, frequency, current, speed (UNS, FRS, NCR, NSP) | 9601, 9602, 9603, 9604 | each | from the motor's plate | the drive's own size | Everything the drive works out about the motor rests on them | NVE41295 p.123-124 | no |
| Motor thermal current (ITH) | 9622 | each | the current on the plate | the drive's own size | With it the drive protects the motor against overload. It forgets the motor's heat when it loses power | PKR47019 p.101, NVE41295 p.293 | no |
| Current limitation (CLI) | 9201 | pump | the current on the plate | 1.5 times the drive's current | Holds the motor at its rated current when hot panels give too little voltage. Mill and cutter keep the factory setting to start | NVE41295 p.138 | no |
| Autotuning (TUN) | 9608 | each | Yes, once, motor cold and its contactor closed | not done | Measures the motor with its cable. The motor may move: nobody near it | PKR47019 p.178, NVE41295 p.124-125, p.293 | no |
| Ramp increment (INR) | 9020 | each | 0.1 s | 0.1 s | The unit of the ramps below. With another one they would be ten times too fast or too slow | NVE41295 p.104, p.212 | yes |
| Acceleration (ACC) | 9001 | pump | 5.0 s | 10.0 s | The time from 0 to 50 Hz. The bearing of a water-filled motor runs on a film of water that is there only from 30 Hz up, and the motor's maker allows 3 s to get there. Another motor: look in its own booklet | PKR47019 p.102, Grundfos MS6000 p.12 | yes |
| Deceleration (DEC) | 9002 | pump | 5.0 s | 10.0 s | The same bearing: from 30 Hz to a stop in 3 s at most | PKR47019 p.102, Grundfos MS6000 p.12 | yes |
| Low speed (LSP) | 3105 | pump | 30 Hz, then up until water comes | 0 Hz | The lowest speed the motor's maker allows. Find the speed at which water comes in full sun and set that, never less than 30 Hz. Mill and cutter keep 0 Hz | PKR47019 p.21, p.102, Grundfos MS6000 p.11 | yes |
| Acceleration (ACC) | 9001 | mill and cutter | 10.0 s | 10.0 s | A heavy stone or knife wheel comes up slowly, with less current. These motors have ordinary bearings that do not mind | PKR47019 p.102 | yes |
| Deceleration (DEC) | 9002 | mill and cutter | 10.0 s | 10.0 s | Quicker, and the turning stone drives the voltage inside the drive up. Longer, and the motor still turns when a silent controller opens the contactors after 20 s | PKR47019 p.102, p.134 | yes |
| Underload delay (ULT) | 14411 | pump | 20 s | 0 s = off | The drive's own stop for a dry well is off from the factory | PKR47019 p.118-119 | yes |
| Underload curve, and the speed from which it counts (LUN, LUL, RMUD) | 14416, 14415, 14414 | pump | measured here: between the torque with water and without flow; from the lowest speed that lifts water | 50%, 0%, 0 Hz | Set the motor law first. Then close the valve for a moment, with water in the well, and note the torque at 50 Hz and at the lowest speed that lifts water. A level switch in the well, on input ETF, is surer | PKR47019 p.118-119 | no |
| Modbus time-out, response to silence (TTO, SLL) | 6005, 7010 | each | 5 s, stop on the ramp | 10 s, freewheel and fault | The controller writes these two itself, at every start and for every motor | NVE41308 p.33, p.66 | no |

Before every start the controller reads the settings marked "yes". If one is wrong it starts nothing and reports which one, what it reads and what it needs (`drive_not_set_up`). The electrician corrects it, resets, and the controller names the next, or starts. The numbers from the plate it cannot check: it does not know the plate.

**Autotuning** needs the motor connected: ask for the machine, let the controller close its contactor, press the stop, tune at the keypad, reset. For the pump, the mill and the cutter in turn.

**What the controllers cannot read.** The electrician does this in the order given:

| Step | Why | Manual |
|---|---|---|
| Take out the wire bridge between STO and P24 | The drive comes with it. While it is in, no button and no switch can take the power from the motor through the drive | PKR47019 p.62 |
| Connect the stop circuit in its place, with shielded cable that runs apart from the motor cables | A noise or a rubbed-through wire must not hold the STO input on. The screen goes to earth | NVE50467 p.79, p.80 |
| Set the safety relay to emergency stop with two channels and to monitored start: application selector 1, start selector 3 | It then answers to somebody who presses the reset and lets go, and not to a button that is stuck | XPSUAF guide EIO0000003465 p.44, p.51, p.53 |
| Motor surge limitation (SVL) for the mill and the cutter: Yes, attenuation time (SOP) 6 µs | From the factory it is off, which is right only up to 4 m of cable, or 10 m with a screen. With 6 µs up to 45 m will do for this drive. The pump has the sine filter instead | NVE41295 p.139-141 |
| Leave the switching frequency (SFR) at 4 kHz | The drive may not go higher with the surge limitation on, and the sine filter is chosen for it | NVE41295 p.138 |
| Write the plates of the three machines into the controller: `pumpKw`, `pumpM3h` and `pumpM` for the pump, `millKw`, `chaffKw` | The drive reports power as a share of the plate, and the controller counts energy, a dry well and, when the water meter is silent, the water from it. With a wrong plate a farmer may pay for twice the water | NVE41295 p.123, our firmware's README |
| Try every stop, with the sheet below | A stop that nobody has tried is not a stop | NVE50467 p.74, p.102 |

**Test sheet for the stops.** Fill it in before the first use, after every work in the cabinet or on the control cable, and once a year. Nobody stands at the hopper or the mouth, and the mill runs empty. Each line is tried twice. First with the pump running: only the STO input can stop it, so this finds a bridge that is still in. Then with the mill, and for the cutter's button and switch with the cutter: both ways have to work, and the drive has to say so itself, because the relay alone would also stop the machine.

| Press or open | Pump running: motor lets go, drive shows STO | Machine running: motor lets go, drive shows STO | Its contactor drops and stays open until the blue reset | Seconds until the machine stands | Date and signature |
|---|---|---|---|---|---|
| Stop button on the cabinet | | |  | | |
| Stop button at the mill | | |  | | |
| Stop button at the cutter | | |  | | |
| Lockable switch at the mill | | | does not apply | | |
| Lockable switch at the cutter | | | does not apply | | |

Then three more: switch the panels off and on again, and mill and cutter must not start before the blue reset; hold the blue button down, press a stop button and pull it out again, and the relay must stay off; take one wire off S12 and then one off S22, and the relay must let go each time.

**Who checks the contactors.** Our controller does, through each contactor's own closed-when-off contact: that the old one is open, that the new one has closed within 0.15 s, and that it stays closed while the motor runs. This drive cannot do it: it has no output contactor command (OCC) and no feedback for one (PKR47019.03 p.96).

## Parts and cost

| Part | Reference | Number | Each | Price |
|---|---|---|---|---|
| Solar drive 4 kW 380-500 V | ATV320U40N4C412 | 1 | ₹29,964 | [shop price](https://electrihub.in/schneider-vfd-atv320u40n4c412) |
| Contactor 12 A 3-pole with 24 V DC coil | LC1D12BD | 3 | ₹3,102 | [shop price](https://eshop.se.com/in/tesys-12a-3p-contactor-with-24v-dc-control.html) |
| Auxiliary contacts 2NC | LADN02 | 1 | ₹1,065 | [price list](https://www.shivengineers.in/assets/price-list-pdf/schneider-electric/Switching%20&%20Controlling.pdf) |
| Auxiliary contacts 4NC | LADN04 | 2 | ₹2,555 | [price list](https://www.shivengineers.in/assets/price-list-pdf/schneider-electric/Switching%20&%20Controlling.pdf) |
| Relay 24 V DC with socket | RXG16BD + RGZE05E | 4 | ₹572 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Relay 24 V DC with gold contacts and socket | RXM4GB2BD + RXZE2M114M | 1 | ₹1,500 | our allowance, no quote yet |
| Mechanical interlock | LAD9V2 | 1 | ₹1,430 | [price list](https://www.shivengineers.in/assets/price-list-pdf/schneider-electric/Switching%20&%20Controlling.pdf) |
| 24 V supply from the panels (150 to 1500 V DC) with 4 A fuse | DDRH-60-24 | 1 | ₹8,000 | our allowance, no quote yet |
| Relay driver with 8 outputs | ULN2803APG | 1 | ₹44 | [shop price](https://www.dnatechindia.com/uln2803apg-8-darlington-transistor-arrays-ic-dip-18-package-buy-in-india.html) |
| Four isolated inputs for 24 V signals | PC817 module | 1 | ₹176 | [shop price](https://www.dnatechindia.com/pc817-4-channel-optocoupler-isolation-module-buy-in-india.html) |
| Emergency stop | XB5AS542N | 3 | ₹476 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Contact block 1NC, two more for each emergency stop | ZBE102N | 6 | ₹166 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Safety relay 24 V DC with manual reset | XPSUAF13AP | 1 | ₹16,400 | our allowance, no quote yet |
| Button blue for the reset | XB5AA61N | 1 | ₹252 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Housing for an emergency stop yellow | XALK01 | 2 | ₹1,164 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Isolator with padlock 16 A 3-pole in its own box | VCF01GE | 2 | ₹7,565 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Contact block 1NO+1NC for that isolator | VZ7 | 2 | ₹2,550 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Ready button | XB5AP31N | 1 | ₹383 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Box for the ready and the reset button | XALD02 | 1 | ₹1,221 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Horn | electronic, 24 V DC, at most 5 W | 1 | ₹500 | [seller's page](https://m.indiamart.com/electrocontrolengineers/industrial-hooters.html) |
| Keypad with 16 keys | 4x4 membrane | 1 | ₹55 | [seller's page](https://m.indiamart.com/proddetail/4x4-membrane-switch-matrix-keypad-22559965512.html) |
| Port chip for the keypad | PCF8574T module | 1 | ₹121 | [shop price](https://www.dnatechindia.com/modules/pcf8574t-i2c-io-extension-board-module-buy-in-india.html) |
| Clock chip with battery | DS3231 module | 1 | ₹350 | [seller's page](https://m.indiamart.com/proddetail/ds3231-rtc-module-precise-real-time-clock-22328039191.html) |
| Water meter DN80 electromagnetic | EMF DN80 | 1 | ₹16,500 | [seller's page](https://www.indiamart.com/proddetail/electromagnetic-flowmeter-2849911943097.html) |
| Edge controller ESP32-S3 with 4G and isolated RS-485 | gateway board | 1 | ₹4,500 | [seller's page](https://www.indiamart.com/proddetail/vajravolt-ai-iot-gateway-board-4g-lte-gps-based-on-esp32-s3-quectel-ec200u-rs485-ethernet-2855338467555.html) |
| Enclosure IP54 with filter fan | - | 1 | ₹9,000 | our allowance, no quote yet |
| Shade roof over the cabinet | - | 1 | ₹2,500 | our allowance, no quote yet |
| Insulation monitor for an unearthed DC system up to 778 V | - | 1 | ₹27,000 | our allowance, no quote yet |
| DC isolator | A9N61690 | 1 | ₹5,500 | our allowance, no quote yet |
| Surge arrester for panels up to 800 V DC | A9L40271 (iPRD 40r) | 1 | ₹14,294 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Two string fuses 25 A gR/gS for 1000 V DC in holders | - | 1 | ₹1,500 | our allowance, no quote yet |
| Blocking diode 1600 V 47 A on an insulated base | SKKD 46/16 | 1 | ₹800 | [seller's page](https://m.indiamart.com/impcat/diode-module.html) |
| Sine filter about 10 A 415 V in its own box | - | 1 | ₹15,000 | our allowance, no quote yet |
| Control cable to the two machines | - | 1 | ₹6,000 | our allowance, no quote yet |
| Cable glands and earthing | - | 1 | ₹6,000 | our allowance, no quote yet |
| Fitting and commissioning | - | 1 | ₹8,000 | our allowance, no quote yet |

What the larger allowances rest on:

- Safety relay 24 V DC with manual reset: Cuts the coils of mill and cutter at every stop and at every sunset, and gives them back only when somebody presses the reset. The sum is the price of its predecessor XPSAF5130 on a seller's page in India (16,399 without tax); a shop in Germany asks 123.55 euros with tax for this one.
- Insulation monitor for an unearthed DC system up to 778 V: Finds the first earth fault, which a residual current device cannot see on panels that are not earthed. A monitor on sale in India costs about this much; whether it takes 778 V DC is not verified.
- Sine filter about 10 A 415 V in its own box: In the pump's cable, right behind its contactor. The pump motor allows 850 V between two phases (Grundfos MS6000 p.12), the drive can give twice the voltage of the panels. Schneider's catalogue lists no sine filter for the ATV320, so this is a filter of another maker until Schneider has answered. The sum is what a 22 kW one costs on a seller's page in India.

Parts with a price we saw ₹1,13,339, allowances ₹1,06,400, with 18% GST **₹2,59,292**. Prices seen on 24 and 25 December 2026; nobody has quoted. The price of the drive is one shop's, 60% below the price printed beside it, so ask for a quote before counting on it. The pump, its borewell, the panels, the mill and the cutter are taken as already there. The battery charger and its packs are an option and not in this sum; the relay that allows it is.

## India's draft rule for multi-machine controllers

MNRE circulated a draft on 12 August 2026 (313-12/2/2026-S&QC). It is not in force. Where we stand:

| It asks for | Where | Met | How |
|---|---|---|---|
| Several outputs, one machine at a time, electrically interlocked | clause 6, p.10 | yes | Three contactors, one closed at a time: checked by the controller through the auxiliary contacts, and by the wiring of all three coils. Pump and mill also have a mechanical interlock; the chaff cutter's contactor has none |
| No changeover by hand | Annexure II item 2, p.23 | yes | The controller switches; the farmer or owner never touches a contactor |
| Its own settings for each machine | Annexure II item 3, p.23 | yes | The drive stores three motor configurations and loads the right one before it starts |
| Runs dry: stop and report | clause 10.3, p.14 | partly | The drive's underload function (ULF), once it is switched on, and a second check in the controller. Both work in the simulation; whether they tell a dry well from weak sun at a real pump is for the bench test |
| Remote monitoring over GSM, hours and litres | clause 13, p.16 | partly | Readings, energy and litres are sent, and one reading a minute is kept for more than five days without a network. The board's 4G modem is driven by the framework's own PPP support, which is compiled and has never run on a board; Wi-Fi to a 4G router is the other way |
| 150% torque for 30 seconds for mills and cutters | clause 6, p.10 | partly | The drive gives 14.3 A for up to 60 seconds, 150% of its rated current (PKR47019.03 p.32); still to be shown with a loaded mill |
| Voltage slope of 10 V/µs at most, or a clean sine | clause 7, p.10 | partly | The pump gets a sine filter; which one is the first question for Schneider, below. The mill and the cutter are fed by the drive without one |
| Conversion 94%, tracking 97 to 98% | clauses 5.1 to 5.3, pp.8-9 | partly | To be read from Schneider's test report |
| Two single-phase outputs as well | Annexure I, p.17 | no | Our design has three-phase machines only. Clause 6 and Annexure I of the draft do not agree on this |

## Open questions for Schneider

1. Which sine filter fits ATV320U40N4C412 at 9.5 A and 4 kHz, and what does it cost in India? The ATV320 catalogue lists none, the drive's menu has no setting for one, and VW3A5402 (15 A) is listed for ATV600 and ATV900 only. May this drive use it, and may the pump be tuned through it?
2. Is there a test report for conversion and tracking efficiency of the solar version?
3. May three motor configurations be switched many times a day? We plan up to six changes.
4. Is a quote possible for the cabinet: drive, isolator, fuses, surge protection, three contactors, interlock, supply?
5. Does the underload function (ULT) also count while the drive holds the speed below its reference to follow the sun? The manual asks for a steady speed (p.118). And does the drive keep these settings for each motor in multimotor mode?
6. The panel string is not earthed. Do the screws of the drive's EMC filter have to come out, as for an IT mains, and which insulation monitor do you recommend at 778 V DC beside this drive?
7. While the drive follows a weak sun, does it hold the motor at its low speed (LSP) or let it turn slower? Our controller stops the pump after three minutes below 30 Hz in both cases.
8. The mill and the cutter have a safety relay on their contactors, and STO comes straight from the buttons so that the submersible pump can start in the morning by itself. Is that enough for NVE50467 p.72 and p.74, or do you want the relay in the STO wire?

## Open on our side

- Nothing in this cabinet has been switched on yet. The first bench test is one contactor made to fail on purpose.
- The network has not run on hardware either. The rules of the controller ran in an emulator that has no radio, with the messages on a serial line. Compiled only: Wi-Fi, the 4G modem of the board on the list (`pio run -e esp32s3`), and TLS to the broker. Before the first use the modem's pins have to be read from the maker's drawing. If the modem gives trouble, a small 4G router in the cabinet does the same over Wi-Fi.
- The 24 V supply, the cabinet, the insulation monitor and the protection are allowances until there is a quote.
- The circuit that holds a contactor until the motor stands is drawn and not tried.
- How long the mill and the cutter turn after a stop has to be measured, and the guards at the hopper and the mouth are not designed.
- The level of the two stop ways together is a target and not worked out yet: a competent person does that with the makers' numbers, and signs the [risk assessment](risk.md).
- Whether three contacts fit in the yellow housing with the stop button (XALK01) has to be seen on the part.
- With several motors on one drive the manual asks for a temperature sensor on each motor (NVE41295 p.293-294). We have none: the drive's own sum of each motor's heat is lost at every power cut.
- The settings are checked by our controllers on the simulated drive only.
- The keypad does not tell the farmer whether a code was taken: the pump starts when it is their time.
