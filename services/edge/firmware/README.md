# SinchaiSlot Edge firmware (ESP32)

PlatformIO project implementing the same protocol as the Python edge simulator
(`../sinchai_edge`, see `docs/edge-protocol.md`): Modbus RTU over RS-485 to the Altivar Solar drive,
MQTT uplink, offline plan, clock chip, unlock codes from the network or a keypad, water meter with the drive as its stand-in, budget
and dry-run cut-off, and the changeover of the one drive between the pump, the flour mill and the chaff cutter.

Build: `pio run` (needs PlatformIO). Provision the keys `secret` (`EDGE_SECRET` of the platform; without it the board refuses every
plan and code), `ssid`, `wpa`, `broker`, `mquser` and `mqpass` (the broker's name and password) at install, in namespace `sinchai` of
the flash partition `edge` (`partitions.csv`), `contactors` = false on a site where the pump is wired straight to the drive (mill and chaff hours are then ignored), and `litres`, the
volume of one pulse of the water meter (100 if it is not set, 0 = no meter). The partition table has changed with the readings, so load the
firmware by cable once (`pio run -t upload`).

| File | What it does |
|---|---|
| `include/config.h` | Pins, registers, limits and periods |
| `include/drive.h` | The drive over Modbus: telemetry, run, stop |
| `include/contactors.h` | Coils and feedback of K1, K2, K3; simulated in the `emulated` build |
| `include/changeover.h` | The changeover sequence, one step per call |
| `include/flow_meter.h` | The water meter's pulses, and when the drive's estimate stands in for it |
| `include/clock_chip.h`, `include/keypad.h` | The clock chip and the keypad on the I2C wires |
| `include/readings.h` | One reading a minute in flash while there is no network |
| `include/charger.h` | When the battery charger may run |
| `include/ready.h` | The ready button and the horn at the mill and the cutter |
| `include/signing.h` | Signatures on plans and commands, the same as `../sinchai_edge/signing.py` |
| `src/main.cpp` | Messages, plan, meter, receipts and the control loop |

## Wiring

Hardware: ESP32 DevKit (WROOM-32) + MAX3485 transceiver to the drive's RJ45 Modbus port.

The gateway board in `docs/schneider/design-pack.md` has an ESP32-S3, which needs other pins: `pio run -e esp32s3` builds for it, with
the pins listed in `include/config.h`. That build is only compiled. Before it is used, check on the board that these pins are
free, and write the part that talks to its 4G modem: until then the firmware goes online through Wi-Fi, for example a 4G router.

| GPIO | Direction | Use | Level |
|---|---|---|---|
| 16, 17 | in, out | RS-485 receive, transmit | Serial2 |
| 4 | out | RS-485 driver enable (DE and RE) | HIGH = send |
| 25, 26, 27 | out | Coils K1 pump, K2 flour mill, K3 chaff cutter, each through an interposing relay | HIGH = on |
| 18, 19, 21 | in, pull-up | Feedback of K1, K2, K3 | LOW = open, HIGH = closed |
| 33 | out | Enable input of the battery charger | HIGH = may charge |
| 13 | in, pull-up | Ready button beside the mill and the chaff cutter, to ground | LOW = pressed |
| 32 | out | Horn, through an interposing relay | HIGH = sounds |
| 34 | in, outside 10 kΩ pull-up | Pulse contact of the water meter, to ground | LOW = closed |
| 23, 22 | both | I2C data and clock: DS3231 clock chip (address 0x68) and PCF8574 port chip of the 4x4 keypad (0x20) | pull-ups on the modules |

- These pins are free on the DevKit, are not strapping or flash pins, and the outputs do not move while the
  chip boots. Put a 10 kΩ pull-down on every output, so that a board without power or in reset means "off".
- Feedback is the built-in normally-closed mirror contact of each contactor, wired to ground. A broken wire then reads "closed",
  and the board refuses to switch anything on.
- Each coil runs through a normally-closed auxiliary contact of each of the other two contactors (LADN02 on each), and pump and mill are also
  interlocked mechanically. The firmware adds its own rule: no coil goes on unless all three feedbacks read open.
- The water meter's cable is long: twisted pair, and 100 nF from pin 34 to ground at the board. The keypad's rows go to P0 to P3 of the
  PCF8574, its columns to P4 to P7. The keypad is on the cabinet door and the port chip right behind it, so the I2C wires stay short.
  A board without a clock chip, a keypad or a water meter works without them.
- The ready button and the horn serve both machines, so both must be in view from the button. The button has to be held until the
  horn sounds. It is an ordinary push button, not the emergency stop, which is wired to the drive's STO input and needs no board.
- On the drive, set once with the motor stopped: Modbus address (ADD), multimotor mode (CHM), CNF1 = C112, CNF2 = C113, and
  the motor data of each configuration. The firmware checks the result: CNFS must confirm every change of motor.
- A board that loses power or restarts lets go of all its relays at once, while the drive only starts to stop after 5 seconds of
  silence. So that no contactor opens under load, each one also holds itself through its own normally-open contact in series with the
  drive's relay R2, which the drive closes while it runs (factory setting "Drive Running"). The interlock contacts stay in series
  with both paths. After the restart the board finds the contactor closed and waits until it reads open.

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
results in `reports/firmware.json`): unlock codes, booked volume, the water meter, budget and dry-well cut-offs, a dead link, power cuts,
full day plans, a day of water, mill and chaff cutter, stuck contactors and broken messages. It has not run on a
physical board, a real drive or real contactors. The emulator has no radio, so the `emulated` build carries the MQTT messages
over the serial port, and the Wi-Fi part is only compiled, not tested. It has no I2C chips and no pulse input either: the bench keeps the
clock chip and the meter's pulses in Modbus registers and types the keys by message, so the wire side of `clock_chip.h`, `keypad.h` and
`flow_meter.h` is compiled and not tested. Register addresses come only from the verified
register map.
