# SinchaiSlot Edge firmware (ESP32)

PlatformIO project implementing the same protocol as the Python edge simulator
(`../sinchai_edge`, see `docs/edge-protocol.md`): Modbus RTU over RS-485 to the Altivar Solar drive,
MQTT uplink, offline plan, clock chip, unlock codes from the network or a keypad, water meter with the drive as its stand-in, budget
and dry-run cut-off, and the changeover of the one drive between the pump, the flour mill and the chaff cutter.

Build: `pio run` (needs PlatformIO). Provision the keys `secret` (`EDGE_SECRET` of the platform; without it the board refuses every
plan and code), `ssid`, `wpa`, `broker`, `mquser` and `mqpass` (the broker's name and password) at install, in namespace `sinchai` of
the flash partition `edge` (`partitions.csv`), `apn` to go online through the 4G modem (only in the `esp32s3` build), `ca`, the broker's CA certificate as PEM text (with
it the board speaks TLS on port 8883 and refuses any other broker; without it plain MQTT on 1883), `contactors` = false on a site where the pump is wired straight to the drive (mill and chaff hours are then ignored), `litres`, the
volume of one pulse of the water meter (100 if it is not set, 0 = no meter), and what stands on the plates of this site's machines: `pumpKw`,
`pumpM3h` and `pumpM` (3.7 kW, 30 m³/h and 20 m if they are not set), `millKw` and `chaffKw`. Without the right pump the estimate that stands in for a silent water meter is wrong. The partition table has changed with the readings, so load the
firmware by cable once (`pio run -t upload`).

| File | What it does |
|---|---|
| `include/config.h` | Pins, registers, limits and periods |
| `include/drive.h` | The drive over Modbus: telemetry, run, stop |
| `include/old_controller.h`, `include/pump_curve.h` | A pump that keeps the controller of another maker: one relay and an energy meter |
| `include/commissioning.h` | The settings of the drive that are read before every start |
| `include/contactors.h` | Coils and feedback of K1, K2, K3; simulated in the `emulated` build |
| `include/changeover.h` | The changeover sequence, one step per call |
| `include/flow_meter.h` | The water meter's pulses, and when the drive's estimate stands in for it |
| `include/clock_chip.h`, `include/keypad.h` | The clock chip and the keypad on the I2C wires |
| `include/readings.h` | One reading a minute in flash while there is no network |
| `include/charger.h` | When the battery charger may run |
| `include/ready.h` | The ready button and the horn at the mill and the cutter |
| `include/signing.h` | Signatures on plans and commands, the same as `../sinchai_edge/signing.py` |
| `src/main.cpp` | Messages, plan, meter, receipts and the control loop |

## Step one: beside another maker's controller
Set `old` = true and the board looks for no Altivar. It runs the pump with one relay and sees it through an energy meter in the cable from
the panels. The drawing, the parts, what can go wrong and the test sheet are in [step-one.md](../../../docs/schneider/step-one.md).

- The relay on pin 25 (the one that would close K1) sits in the controller's remote-stop or float input, where an open wire has to mean stop. The red
  button's first contact is in the same wire, so the controller stops without our software. A board without power lets go of the relay, and the pump stands.
- The button's second contact is on pin 19 (where the feedback of K2 would be; 9 on the ESP32-S3), through an optocoupler: LOW = the button is out, HIGH = pressed or a broken
  wire. The pump then stays off after the button is let go, also after a power cut, until a reset, and the reset is refused while it is in. This is an ordinary stop and no safety function.
- The energy meter hangs on the RS-485 pins in place of the drive. Its settings are `oldMeter` (address, 1), `oldPower` (first register, 4100),
  `oldUnit` (what one unit is in kW, 0.001) and `oldBaud` (9600, 8N1). They fit the RISH DC2111 MOD in the parts list, which gives watts as a
  float, high word first. For a meter in kW, `oldUnit` is 1. `oldIdle` (0.05 kW) is
  the power below which its pump counts as standing: read the meter while the pump stands and take twice of it.
- The meter gives the power and not the speed. The board works the speed out from the pump's curve, only to judge a sun that is too weak.
- Water is billed by the water meter alone. When that is silent, a pump that takes power may be running dry: after 3 minutes it is stopped (`dry_run_cutoff`).
- In weak sun a dry pump takes less than a pump needs to lift water, so its power proves nothing. After 5 minutes without a pulse it rests for 10 (`pump_low_sun`), and at the third time in a
  row it is taken for a dry well. A pulse in between shows that it was only the sun.
- Such a controller reports no faults. Told to run and taking nothing for 10 minutes gives `controller_idle`: somebody should look at its display. Told to stop and still taking more than `oldIdle`
  after a minute gives `controller_runs_on`: the relay sticks, or the input works the wrong way round. The red button still stops it.
- There is no second motor: `contactors` counts as false, and mill and chaff hours are ignored.

None of this has run on a real pump. In the emulator it is `test_another_makers_controller_is_run_by_a_relay_and_paid_by_the_water_meter` and the tests after it.

## Wiring

Hardware: ESP32 DevKit (WROOM-32) + MAX3485 transceiver to the drive's RJ45 Modbus port.

The gateway board in `docs/schneider/design-pack.md` has an ESP32-S3, which needs other pins: `pio run -e esp32s3` builds for it, with
the pins listed in `include/config.h`. That build also has the 4G modem (`-DSINCHAI_4G`), through the PPP support of the framework, on UART1.
It is only compiled and has never run. Before it is used, check on the board that the pins are free, put the modem's two pins into
`platformio.ini` (the numbers there only fill the place), and see whether the modem needs a pulse on its power key first: the firmware
gives none. The SIM card must not ask for a PIN. Without an `apn` the board goes online through Wi-Fi, for example a 4G router in the cabinet.

| GPIO | Direction | Use | Level |
|---|---|---|---|
| 16, 17 | in, out | RS-485 receive, transmit | Serial2 |
| 4 | out | RS-485 driver enable (DE and RE) | HIGH = send |
| 25, 26, 27 | out | Coils K1 pump, K2 flour mill, K3 chaff cutter, each through an interposing relay | HIGH = on |
| 18, 19, 21 | in, pull-up | Feedback of K1, K2, K3, each through an optocoupler | LOW = open, HIGH = closed |
| 33 | out | Enable input of the battery charger | HIGH = may charge |
| 13 | in, pull-up | Ready button beside the mill and the chaff cutter, through an optocoupler | LOW = pressed |
| 32 | out | Horn, through an interposing relay | HIGH = sounds |
| 34 | in, outside 10 kΩ pull-up | Pulse contact of the water meter, to ground | LOW = closed |
| 23, 22 | both | I2C data and clock: DS3231 clock chip (address 0x68) and PCF8574 port chip of the 4x4 keypad (0x20) | pull-ups on the modules |

- These pins are free on the DevKit, are not strapping or flash pins, and the outputs do not move while the
  chip boots. Put a 10 kΩ pull-down on every output, so that a board without power or in reset means "off".
- Feedback is a normally-closed contact of each contactor: the built-in one of K1, and one of the block LADN04 on K2 and on K3, whose built-in
  contacts belong to the safety relay. These contacts need at least 17 V and 5 mA, so they switch 24 V to the inputs of a PC817 optocoupler
  board, whose outputs pull the pins to ground. A broken wire reads "closed", and the board refuses to switch anything on.
- Each coil runs through a normally-closed auxiliary contact of each of the other two contactors (LADN02 on K1, LADN04 on K2 and K3), and pump and mill are also
  interlocked mechanically. The firmware adds its own rule: no coil goes on unless all three feedbacks read open.
- The water meter's cable is long: twisted pair, and 100 nF from pin 34 to ground at the board. The keypad's rows go to P0 to P3 of the
  PCF8574, its columns to P4 to P7. The keypad is on the cabinet door and the port chip right behind it, so the I2C wires stay short.
  A board without a clock chip, a keypad or a water meter works without them.
- The ready button and the horn serve both machines, so both must be in view from the button. The button has to be held until the
  horn sounds. A press counts for 2 minutes. It is an ordinary push button, not an emergency stop. Those need no board: one on the cabinet, one
  at the mill, one at the cutter, and a contact of the lockable switch at each of the two machines, all in series from the drive's P24 to its STO input,
  after the factory's wire bridge between STO and P24 has been taken out (PKR47019 p.62).
- A safety relay with a blue reset button cuts the 24 V of the coils of K2 and K3 at every emergency stop and at every sunset (`docs/schneider/design-pack.md`). The
  ready button gets its 24 V through this relay, so before the reset a press does nothing and the board goes on waiting.
- The outputs go to the relays through a ULN2803A, eight transistors that switch 24 V. Its inputs have resistors to ground, so a floating pin means "off" there too.
- The board watches the feedback of the contactor whose motor is running. When it opens, everything stops until somebody resets it.
- A board that loses power or restarts lets go of all its relays at once, while the drive only starts to stop after 5 seconds of
  silence. So that no contactor opens under load, each one also holds itself through its own normally-open contact in series with the
  drive's relay R2, which the drive closes while it runs (factory setting "Drive Running"). The interlock contacts stay in series
  with both paths. After the restart the board finds the contactor closed and waits until it reads open.

## Setting up the drive

As it comes from the factory the Altivar Solar does not take commands over Modbus, and its own stop for a dry well is switched off. Set this at the
drive's keypad, once, with every motor stopped. "each" means for each of the three motors. The source is `docs/schneider/commissioning.yaml`.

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

The firmware reads the settings marked "yes" before every start (`include/commissioning.h`). One that is wrong stops everything, and the event
`drive_not_set_up` names it. CNFS must also confirm every change of motor.

## Control loop

- At boot all coils are off and nothing is connected, so the first job of the day also goes through the changeover.
- Each step of the changeover is one pass of the loop, every 0.1 s, with messages served in between. The same holds for
  starting the drive. A helper task calls the MQTT broker, so a dead internet line does not hold up the drive.
- A drive that gives no valid answer for 10 seconds gets one last stop. Then the board says nothing on that cable, so that the
  drive's own 5 second timer stops the motor, and opens the contactors after 20 seconds. It asks again every 30 seconds.
- A mill or cutter starts only after the ready button and 5 seconds of horn. A button that sticks counts once, a cut wire never.
- A loop that hangs for 30 seconds restarts the board.
- A DS3231 loses its time only when its battery is empty; it then says so, and the board waits for NTP or a phone.
- The charger has no meter on this board. Telemetry says whether it is enabled (`charger_on`); no energy is reported for it.

Status: the compiled binary runs in an ESP32 emulator against the simulated Altivar drive (`make firmware-evidence`,
results in `reports/firmware.json`): unlock codes, booked volume, the water meter, budget and dry-well cut-offs, a dead link, power cuts, a drive that is not set up,
full day plans, a day of water, mill and chaff cutter, stuck contactors and broken messages. It has not run on a
physical board, a real drive or real contactors. The emulator has no radio, so the `emulated` build carries the MQTT messages
over the serial port, and Wi-Fi, 4G and TLS are only compiled, not tested. It has no I2C chips and no pulse input either: the bench keeps the
clock chip and the meter's pulses in Modbus registers and types the keys by message, so the wire side of `clock_chip.h`, `keypad.h` and
`flow_meter.h` is compiled and not tested. Register addresses come only from the verified
register map.
