# Edge protocol (MQTT)

One protocol for the Python edge simulator (`services/edge/sinchai_edge`) and the ESP32 firmware
(`services/edge/firmware`). JSON payloads, QoS 1, UTF-8.

| Topic | Direction | Retained | Payload |
|---|---|---|---|
| `sinchai/<pump>/plan` | cloud → edge | yes | `{pump_id, version, budget_remaining_m3, load_kwh: {mill, chaff, battery}, slots: [{start, end, kind, booking_id, m3, paid}]}`; `kind` is `water`, `mill`, `chaff`, `battery` or `idle` |
| `sinchai/<pump>/cmd` | cloud → edge | no | `{type: "unlock", booking_id, code}` · `{type: "stop"}` · `{type: "reset_fault"}` · `{type: "time", local_epoch}` |
| `sinchai/<pump>/telemetry` | edge → cloud | no | drive telemetry (state, freq_hz, power_kw, energy_kwh, fault, ...) + `active_booking`, `load`, `budget_left_m3`; the firmware adds `drive_ok`, `contactors: {K1, K2, K3}`, `charger_on`, `held` |
| `sinchai/<pump>/event` | edge → cloud | no | `plan_accepted`, `unlocked`, `unlock_rejected`, `slot_started`, `slot_completed {start, ts, m3, kwh, method}`, `load_completed {load, day, start, ts, kwh}`, `changeover {from, to, seconds}`, `changeover_failed {why}`, `mill_low_sun`, `start_failed`, `restart`, `stopped`, `acknowledged {fault}`, `drive_fault {fault, lft}`, `dry_run_cutoff`, `budget_cutoff`; the firmware adds `boot {plan_version}`, `clock_set` and `bad_message {why}` |

Rules
- `start`/`end` are local ISO times to the minute; a slot runs only if `kind = water`, `paid = true`
  (or unlocked on the device), no fault, budget left, and delivered < `m3`.
- A plan with a version lower than or equal to the held plan is ignored. Payment flags already
  granted on the device are kept across plan versions.
- `slot_completed` carries the booking's totals so far (`m3`, `kwh`) and the time its water ran (`start` to `ts`).
  The platform writes a receipt for the difference from earlier receipts of that booking, so a repeated message
  adds nothing and a lost one is made up by the next.
- Slots of one booking that follow each other are one run and one receipt. A new plan does not interrupt the
  farmer whose water is running.
- Events are stamped when they happen, not when they are sent.
- `stop` holds: nothing starts again until somebody sends `reset_fault`, not for the next farmer and not after a power cut, because
  whoever stopped the machine may have a hand in it. The red button on the cabinet does not depend on any of this: it is
  wired to the drive's STO input.
- With no clock (no NTP yet and no `time` command after a power cut) the pump stays off.
- The edge keeps working with no uplink: plan, unlock counter, delivered volumes and budget use are
  persisted to flash/disk; telemetry and events queue in an outbox and flush in order on reconnect. The firmware
  keeps up to 64 unsent events in flash and the last 60 telemetry readings in memory, and saves the meter every
  minute, so a power cut loses at most a minute of metering.

One drive, several machines
- For a `mill` or `chaff` slot the edge switches the drive's output to that motor (stop, 0 Hz, open the contactor,
  check it, load that motor's settings, close the next contactor, check it, start) and runs it until the slot ends
  or the machine has used its `load_kwh` for the day.
- A water slot that is still unpaid when it starts is given to the mill, so the sun is not lost. If the farmer pays
  or enters the code during the slot, the pump takes over.
- The mill is stopped for the rest of its slot when power stays under 2 kW for 3 minutes.
- The battery charger is allowed only while the drive runs at full speed or stands still with nothing to run. The
  drive and the charger both search for the panels' best working point, and two of them on one string disturb each other.
- `load_completed` carries the machine's energy for the day so far. The platform writes a receipt for the
  difference from earlier receipts, as it does for water.
- A contactor that sticks or does not close stops everything (`changeover_failed`). Nothing starts again until
  somebody sends `reset_fault`, and then all three contactors are checked again.
- A slot that ends, a fault or a `stop` during a changeover leaves the next motor off.
- The drive reports power as a share of the rated power of the motor it is set for: 3.7 kW pump, 3.7 kW mill, 1.5 kW cutter.
- The firmware has no meter on the battery charger, so it reports only whether the charger is allowed. The Python controller
  also reports its energy.
- A drive that does not answer, or stops by itself, is started again every 30 seconds.

Unlock codes
- `code = HMAC-SHA256(secret, "<pump>|<booking>|<m3 x 10>|<counter>")`, first 8 bytes as a big-endian
  integer, mod 10^9, zero-padded to 9 digits.
- The device accepts counters `last+1 .. last+49` and then stores the accepted counter: each code
  works once, and old codes cannot be replayed.

Drive side
- Modbus RTU (RS-485, 19200 8E1, NVE41308 p.32-33) or TCP gateway to the Altivar Solar ATV320, using
  only registers marked verified in `docs/schneider/register_map.yaml`.
- Start: CMD 0x0006 → wait ETA&0x6F = 0x21 → LFR → CMD 0x000F → wait 0x27. Stop: CMD 0x0007.
  Fault reset: CMD 0x0000 then 0x0080 (NVE41308 p.46, p.51-52).
- Commissioning writes TTO (6005) = 5.0 s and SLL (7010) = 2, a ramp stop. If the board or its cable dies, the
  drive stops the pump by itself within 5 seconds and has no fault to clear. On the factory setting (SLL = 1) the
  same event trips SLF1 and somebody has to reset the drive (NVE41316 Enumerations, NVE41308 p.66).

Checked on the firmware
- `make firmware-evidence` runs the compiled ESP32 binary in an ESP32 emulator against the simulated drive and
  tests each rule above, including power cuts and a dead link. Results: `reports/firmware.json`. It has not run on
  a physical board, and the emulator has no radio: messages travel over the serial port instead of Wi-Fi.
