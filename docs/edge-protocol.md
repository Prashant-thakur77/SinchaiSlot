# Edge protocol (MQTT)

One protocol for the Python edge simulator (`services/edge/sinchai_edge`) and the ESP32 firmware
(`services/edge/firmware`). JSON payloads, QoS 1, UTF-8.

| Topic | Direction | Retained | Payload |
|---|---|---|---|
| `sinchai/<pump>/plan` | cloud → edge | yes | `{pump_id, version, budget_remaining_m3, load_kwh: {mill, chaff, battery}, slots: [{start, end, kind, booking_id, m3, paid}], mac}`; `kind` is `water`, `mill`, `chaff`, `battery` or `idle` |
| `sinchai/<pump>/cmd` | cloud → edge | no | `{type: "unlock", booking_id, code}` (without `booking_id`: whichever booking the code was made for) · `{type: "stop"}` · `{type: "reset_fault", stop_n, mac}` · `{type: "time", local_epoch, mac}` (firmware only) |
| `sinchai/<pump>/telemetry` | edge → cloud | no | drive telemetry (state, freq_hz, power_kw, energy_kwh, fault, ...) + `active_booking`, `load`, `budget_left_m3`, `drive_ok`, `held`, `tripped`, `stop_n`, `stop_seen`, `waiting_ready`; the firmware adds `contactors: {K1, K2, K3}`, `charger_on`. `stored: true` marks a reading taken while there was no network. While the drive does not answer, `drive_ok` is false and the readings of the drive are null (Python) or missing (firmware) |
| `sinchai/<pump>/event` | edge → cloud | no | `plan_accepted {version}`, `plan_refused {why, version}`, `command_refused {command, why}`, `unlocked`, `unlock_rejected {booking_id, why}` (`why` is `wrong`, `used` or `wait`; `booking_id` is null for a wrong code that came alone), `slot_started`, `slot_completed {start, ts, m3, kwh, method, drive_m3}`, `meter_silent {booking_id, since_s}`, `meter_mismatch {booking_id, meter_m3, drive_m3}`, `load_completed {load, day, start, ts, kwh}`, `changeover {from, to, seconds}`, `changeover_failed {why}`, `drive_not_set_up {load, setting, reads, needs}`, `mill_low_sun`, `chaff_low_sun`, `pump_low_sun {booking_id, freq_hz, until}`, `start_failed`, `restart`, `stopped {by}`, `stop_seen`, `stop_not_seen {load}`, `reset_refused {why}`, `drive_silent {load}`, `drive_answers {after_s}`, `controller_idle {booking_id}` (another maker's controller was told to run and takes no power for 10 minutes), `controller_runs_on {power_kw}` (it was told to stop and still takes power after a minute), `ready_pressed {load, by}`, `horn {load, seconds}`, `acknowledged {fault}`, `drive_fault {fault, lft}`, `dry_run_cutoff`, `budget_cutoff`; the firmware adds `boot {plan_version, clock}`, `clock_set` and `bad_message {why}` |
| `sinchai/<pump>/bench` | edge → cloud | no | only the small pump on the table ([bench.md](bench.md)): `{board: "esp32" or "simulated", phase, clock, plan_version, booking_id, litres, last: {booking_id, litres}, stop_n, held, tripped, float_water, float_fitted, flow_fitted, ma, mv, sun_pct, ml_min, pwm_pct, rssi}`; twice a second. A reading without its sensor is missing. `last` is the run before, for an app that missed its end |

Rules
- `start`/`end` are local ISO times to the minute; a slot runs only if `kind = water`, `paid = true`
  (or unlocked on the device), no fault, budget left, and delivered < `m3`.
- A plan is taken over only if its signature is right, it is for this pump and its version is higher than the held one. Otherwise
  nothing changes and `plan_refused` says why: `signature`, `pump_id` or `version`. The same version again is ignored without an
  event, because the broker sends its last plan on every connection. Payment flags already
  granted on the device are kept across plan versions.
- `slot_completed` carries the booking's totals so far (`m3`, `kwh`) and the time its water ran (`start` to `ts`).
  The server writes a receipt for the difference from earlier receipts of that booking, so a repeated message
  adds nothing and a lost one is made up by the next.
- Slots of one booking that follow each other are one run and one receipt. A new plan does not interrupt the
  farmer whose water is running.
- Events are stamped when they happen, not when they are sent.
- `stop` holds: nothing starts again until somebody sends `reset_fault`, not for the next farmer and not after a power cut, because
  whoever stopped the machine may have a hand in it. The event `stopped` says who it was in `by`:
  - `person`: the command `stop`.
  - `wire`: a red button, on the cabinet or at one of the two machines, or a switch at a machine that was turned off. They are wired to the drive's STO input and work without the controller. The
    controller reads it from the drive (HMIS 3240 = 30, seen at any moment, also while nothing runs) and holds, so letting the
    button go starts nothing. A reset while the button is still in is refused (`reset_refused`). All coils are switched off, so the next start looks at the
    three contactors again. The buttons also open K2 and K3 through the safety relay; together with HMIS 30 that is this stop, without it
    it is `changeover_failed`. The relay stays off, also after every sunset, until somebody presses its blue button beside the machines. No command and no
    code can do that. The ready button is fed through it, so before that the controller waits with `waiting_ready`.
  - `machine`: a mill or cutter that stopped turning and the controller did not ask for it.
- The drive comes with a bridge from P24 to its STO input (PKR47019 p.62), and while it is in, no red button does anything. So a mill or cutter is not started
  until the drive has once reported an emergency stop since the controller was set up: `stop_not_seen` names the machine that was refused, `stop_seen` goes out at the
  first press, and the telemetry carries it. The pump runs without it. This shows that one stop works, not each of them, and the manual allows no safety
  use of what the drive reports (NVE50467 p.60). The electrician tries every button and switch and writes it down (`docs/schneider/design-pack.md`).
- A mill or cutter is never started again by the controller. The pump is, every 30 seconds, when it stopped by itself and it
  was not the emergency stop: a submersible pump has no hand near it.
- `tripped` in the telemetry says what else keeps everything off until `reset_fault`: a drive fault, `dry_run`, `changeover` or `drive_setup`. It
  is saved like a stop. The cause may be gone after a power cut, because the drive forgets most faults and a contactor that stuck
  once looks healthy, but nobody has looked yet.
- Too little sun for the drive (USF) is not a trip. It comes every evening and clears by itself (PKR47019 p.160): the pump goes on when
  the sun is back (after a rest when its last start did not last), a mill or cutter is held.
- The pump rests when the sun is too weak for its motor (`pump_low_sun`): it turned below 30 Hz for 3 minutes, or its start ended in USF before it
  had turned at 30 Hz or more for 3 minutes. The bearing of a water-filled motor needs 30 Hz (Grundfos MS6000 p.11, p.12). After 10 minutes (`until`)
  it is tried again in whatever paid slot is due, so at most five starts an hour; the motor's maker allows 30. The booking keeps its right to all of its water, and its
  receipt shows what has come so far. A cloud of 2 minutes stops nothing.
- Before every start the controller reads the settings of the drive that it can check (`docs/schneider/commissioning.yaml`). When one is wrong
  nothing starts and `drive_not_set_up` names it, with what the drive says and what it needs. After the correction and a reset the
  next one is looked at.
- The drive's status word (ETA bit 3) says that there is a fault. LFT names it; a number that is not in our list, 0 included, is a
  fault all the same: `drive_fault {fault: "LFT 250", lft: 250}`, held until `reset_fault`.
- A controller that hears no valid answer from the drive for 10 seconds sends one last stop and is then silent on that cable,
  because every request, also one whose answer gets lost, resets the drive's own 5 second timer. The drive stops the motor by
  that timer. The receipt is closed with the volume of the last answer, `drive_silent` goes out, and 20 seconds later (5 s
  timer, a ramp of at most 10 s, which is checked before the start, 5 s more) the contactors open. After that the controller asks once every 30 seconds. When the drive answers and stands still
  (a running one gets a stop first) it is commissioned again, `drive_answers` goes out and the plan goes on.
- The edge keeps working with no uplink: plan, payments, delivered volumes and budget use are persisted to flash/disk.
  The firmware saves them every minute, so a power cut loses at most a minute of metering.
- A run that a power cut ends goes on under its first start time if it is still its turn. If not, its receipt goes out after the restart, up
  to the minute it was last seen running, so that the next run of the same booking carries only its own water.

Water
- With a water meter, its pulses decide what is billed and what counts against the budget: `method` is `meter`. One pulse is 100 litres
  unless the site is set up for another volume (`litres` in the firmware, 0 = no meter). An 80 mm mechanical meter gives a pulse
  for every 100 litres, 1 m3 or 10 m3, so order the 100 litre one; an electromagnetic one can be set to 100.
- Without a meter the water is estimated from the drive, from its speed through the pump's curve, and only while speed and power belong
  together: `method` is `drive-estimate`.
- When the pump runs for 3 minutes without a pulse, and the drive says that at least three pulses of water came, `meter_silent` goes out.
  From then on, and for those minutes, the drive's estimate is billed, and the booking's `method` is `drive-estimate`. When pulses come again the meter
  decides again; what it counted unseen is not billed a second time.
- When meter and drive differ by more than 20% over one run of at least 1 m3, `meter_mismatch` goes out: a closed valve, a leak before the
  meter, a worn pump or a wrong setting. The meter's figure is billed. `drive_m3` in the receipt message is always the drive's figure.
- What still runs through the meter after the pump was stopped is nobody's bill, but it counts against the budget.

Without a network
- Time: a clock chip with a battery (DS3231) is read when the board starts and once an hour, and set whenever the time comes from NTP or
  from a `time` command. `boot` says `clock: "chip"`, or null. With no chip, no NTP yet and no `time` command after a power cut,
  nothing starts. The Python controller uses the clock of its computer.
- Codes: on the keypad a farmer or the operator types the nine digits and `#`. The controller finds the booking it was made for among
  those of its plan that are not paid. `*` begins again. `0` and `#` is the reset of somebody who stands at the machine, the same as a signed
  `reset_fault`: refused while the red button is in, and a mill or cutter still waits for its ready button.
- Events wait until they are sent, also through a power cut: the last 64 in the flash of the firmware, the last 10,000 on the disk of the Python
  controller. One may come twice after a power cut; the server ignores the second.
- Readings are not queued with the events. When one cannot be sent, one a minute is kept, for at least 3 days (firmware: 5.6 days in
  flash, Python: 4 days on disk); the oldest goes first. They are sent after the events with their own time and `stored: true`,
  beside the live ones, and one may come twice after a power cut. The firmware's stored readings have no `active_booking`.

One drive, several machines
- For a `mill` or `chaff` slot the edge switches the drive's output to that motor (stop, 0 Hz, open the contactor,
  check it, load that motor's settings, close the next contactor, check it, start) and runs it until the slot ends
  or the machine has used its `load_kwh` for the day.
- A water slot that is still unpaid when it starts is given to the mill, so the sun is not lost. If the farmer pays
  or enters the code during the slot, the pump takes over.
- The mill is stopped for the rest of its slot when power stays under 2 kW for 3 minutes, the cutter under 0.6 kW.
- The battery charger is for sun that the drive cannot use: the drive runs at full speed, or stands still with nothing to run. The
  drive and the charger both search for the panels' best working point, and two of them on one string disturb each other.
  It goes on after 5 minutes of spare sun and then stays on for at least 10 minutes, so a small cloud does not switch it. It goes off
  earlier only when the drive runs below 45 Hz for a minute, when the batteries have had their energy for the day, or when the drive is silent.
  After that it stays off for at least 10 minutes. On a day with clouds that is a few switches an hour, and never more than about ten.
- `load_completed` carries the machine's energy for the day so far. The server writes a receipt for the
  difference from earlier receipts, as it does for water.
- A contactor that sticks or does not close stops everything (`changeover_failed`). Nothing starts again until
  somebody sends `reset_fault`, and then all three contactors are checked again.
- The same when a contactor opens while its motor runs. All of this is checked by the controller through each contactor's feedback
  contact. The Altivar Solar cannot do it (PKR47019 p.96), and set up for contactors it does not report a motor that is cut off (p.173).
- A slot that ends, a fault or a `stop` during a changeover leaves the next motor off.
- The drive reports power as a share of the rated power of the motor it is set for: 3.7 kW pump, 3.7 kW mill, 1.5 kW cutter.
- The firmware has no meter on the battery charger, so it reports only whether the charger is allowed. The Python controller
  also reports its energy.
- A drive that does not start is tried again every 30 seconds.

Machines fed by hand (mill and chaff cutter)
- When their time comes, `waiting_ready` in the telemetry names the machine, and nothing moves. Somebody at the machine looks that all
  hands are clear and presses the ready button (`ready_pressed`). Then the horn sounds for 5 seconds (`horn`), and only then
  the changeover or the start begins. Until then the sun goes to nobody or to the battery charger.
- A press is good for one run and for 2 minutes: whoever pressed is then still beside the machine. It is used up when the machine starts, and it is
  forgotten after a stop, a fault, a start that failed, a silent drive and a power cut. A press while a mill or cutter runs or before
  a reset does nothing. No message can press the button.
- One button and one horn serve both machines, so both must be in view from the button.
- In the simulated village and on the demo clock a simulated helper presses it; `by` is then `simulated helper`, else `button`.

Signatures
- `mac` is HMAC-SHA256 with the pump's secret (`EDGE_SECRET`, the same as for the codes) over a text made from the message, as 64 lowercase
  hex digits. Both sides make the text from the values, so the order and spacing of the JSON do not matter.
- The text of a plan has one line for the plan and one for each slot, in the order of `slots`, joined by a line feed (0x0A), with none at the end:

  ```
  plan|<pump_id>|<version>|<budget_remaining_m3>|<load_kwh.mill>|<load_kwh.chaff>|<load_kwh.battery>
  <start>|<end>|<kind>|<booking_id>|<m3>|<paid>
  ```

  m3 and kWh are whole thousandths, `floor(x * 1000 + 0.5)`; the sender rounds them to three decimals first. A number that is missing or
  null is `0`, a missing booking is empty, `paid` is `1` or `0`. Texts are taken as they are. One that contains `|` or a control
  character is refused. Other fields are not signed, and the controller does not use them.
- Example with the secret `test-secret`. The plan `{"pump_id": "P1", "version": 2, "budget_remaining_m3": 120.5, "load_kwh": {"mill": 8.0,
  "chaff": 2.75}, "slots": [{"start": "2024-12-10T10:00", "end": "2024-12-10T10:30", "kind": "water", "booking_id": "B1", "m3": 12.345,
  "paid": true}, {"start": "2024-12-10T10:30", "end": "2024-12-10T11:00", "kind": "idle"}]}` gives

```
plan|P1|2|120500|8000|2750|0
2024-12-10T10:00|2024-12-10T10:30|water|B1|12345|1
2024-12-10T10:30|2024-12-10T11:00|idle||0|0
```

  and `mac` = `3a9580d6628120e988b24ac6343591930fe3428a4133a96f95032bfeaa6f12cc`.
- The text of a command is `<type>|<pump_id>|<number>`. For `reset_fault` the number is `stop_n`: the controller counts every stop and
  fault, keeps the count through a power cut and reports it. A reset ends only the stop it names, so an old one cannot be sent again.
  `reset_fault|P1|3` gives `ae19aada7ddf2bc066392c1c4a3f5148b28dc601d72c1f9cdec33346c6ee0027`. For `time` the number is `local_epoch`, and a time more than an
  hour behind the board's own clock is refused.
- A refused command changes nothing and is reported: `command_refused {command, why}`, `why` is `signature` or `old`.
- `stop` needs no signature: stopping is always allowed. `unlock` needs none either: its code is made with the secret and opens only the booking that was paid.
- A controller without a secret refuses every signed message.
- In Python everything goes through `sinchai_edge.signing.sign_plan` and `sign_command`; the server sends through `bridge.publish_plan`
  and `bridge.send_command`.
- The broker lets nobody in without a name and a password (`MQTT_USER`, `MQTT_PASSWORD`).
- Encryption is a setting: with the broker's CA certificate (`MQTT_CA` for the Python controller, `ca` in the firmware) the controller speaks TLS on port 8883
  and gives its name and password to no other broker. The broker of the demo has no TLS port, so for a real pump one has to be opened.
  Without it the signatures still hold, but readings and receipts can be read on the way.

Unlock codes
- `code = HMAC-SHA256(secret, "<pump>|<booking>|<m3 x 10>")`, first 8 bytes as a big-endian
  integer, mod 10^9, zero-padded to 9 digits. `m3 x 10` is `(thousandths + 50) / 100` in whole numbers.
- A code opens one booking for the volume that was paid, and the booking is then paid, so the same code again is refused as `used`.
  The server needs nothing from the pump to make it, and farmers may type their codes in any order, also after days without a network.
- After five wrong codes in a row no code is looked at for five minutes (`why: "wait"`).

Drive side
- Modbus RTU (RS-485, 19200 8E1, NVE41308 p.32-33) or TCP gateway to the Altivar Solar ATV320, using
  only registers marked verified in `docs/schneider/register_map.yaml`.
- The Python controller takes either: `--drive tcp://<gateway>:502`, or `--serial-port /dev/ttyUSB0` for an RS-485 adapter
  (`--baudrate` as TBR in the drive). The serial line is tested against the simulated drive with the same bytes as on a cable, not on a real one.
- Start: CMD 0x0006 → wait ETA&0x6F = 0x21 → LFR → CMD 0x000F → wait 0x27. Stop: CMD 0x0007.
  Fault reset: CMD 0x0000 then 0x0080 (NVE41308 p.46, p.51-52).
- Commissioning writes TTO (6005) = 5.0 s and SLL (7010) = 2, a ramp stop. If the board or its cable dies, the
  drive stops the pump by itself within 5 seconds and has no fault to clear. On the factory setting (SLL = 1) the
  same event trips SLF1 and somebody has to reset the drive (NVE41316 Enumerations, NVE41308 p.66).

Checked on the firmware
- `make firmware-evidence` runs the compiled ESP32 binary in an ESP32 emulator against the simulated drive and
  tests each rule above, including power cuts and a dead link. Results: `reports/firmware.json`. It has not run on
  a physical board, and the emulator has no radio: messages travel over the serial port instead of Wi-Fi. The firmware's Wi-Fi, 4G and TLS are only compiled.
