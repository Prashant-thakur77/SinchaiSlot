# SinchaiSlot Edge firmware (ESP32)

PlatformIO project implementing the same protocol as the Python edge simulator
(`../sinchai_edge`, see `docs/edge-protocol.md`): Modbus RTU over RS-485 to the Altivar Solar drive,
MQTT uplink, offline plan, unlock codes, drive-as-meter, budget and dry-run cut-off, and the changeover of the one
drive between the pump, the flour mill and the chaff cutter.

Build: `pio run` (needs PlatformIO). Provision the keys `secret`, `ssid`, `wpa`, `broker` at install, in namespace `sinchai` of
the flash partition `edge` (`partitions.csv`), and `contactors` = false on a site where the pump is wired straight to the drive (mill and chaff hours are then ignored).

| File | What it does |
|---|---|
| `include/config.h` | Pins, registers, limits and periods |
| `include/drive.h` | The drive over Modbus: telemetry, run, stop |
| `include/contactors.h` | Coils and feedback of K1, K2, K3; simulated in the `emulated` build |
| `include/changeover.h` | The changeover sequence, one step per call |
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

- These pins are free on the DevKit, are not strapping, flash or input-only pins, and the outputs do not move while the
  chip boots. Put a 10 kΩ pull-down on every output, so that a board without power or in reset means "off".
- Feedback is the built-in normally-closed mirror contact of each contactor, wired to ground. A broken wire then reads "closed",
  and the board refuses to switch anything on.
- Each coil runs through a normally-closed auxiliary contact of each of the other two contactors (LADN02 on each), and pump and mill are also
  interlocked mechanically. The firmware adds its own rule: no coil goes on unless all three feedbacks read open.
- On the drive, set once with the motor stopped: Modbus address (ADD), multimotor mode (CHM), CNF1 = C112, CNF2 = C113, and
  the motor data of each configuration. The firmware checks the result: CNFS must confirm every change of motor.
- Open point: a board that loses power or restarts drops all contactors at once, while the drive only starts to stop after
  5 seconds of silence. The contactor then opens under load and the drive may report a lost motor phase. This has to be
  settled with an electrician before a real installation.

## Control loop

- At boot all coils are off and nothing is connected, so the first job of the day also goes through the changeover.
- Each step of the changeover is one pass of the loop, every 0.1 s, with messages served in between. The same holds for
  starting the drive. A helper task calls the MQTT broker, so a dead internet line does not hold up the drive.
- A loop that hangs for 30 seconds restarts the board.
- The charger has no meter on this board. Telemetry says whether it is enabled (`charger_on`); no energy is reported for it.

Status: the compiled binary runs in an ESP32 emulator against the simulated Altivar drive (`make firmware-evidence`,
results in `reports/firmware.json`): unlock codes, booked volume, budget and dry-well cut-offs, a dead link, power cuts,
full day plans, a day of water, mill and chaff cutter, stuck contactors and broken messages. It has not run on a
physical board, a real drive or real contactors. The emulator has no radio, so the `emulated` build carries the MQTT messages
over the serial port, and the Wi-Fi part is only compiled, not tested. Register addresses come only from the verified
register map.
