# Architecture

![Who pays whom, what the server does, and what stands at the pump in step one and in step two](architecture.png)

## Layers (EcoStruxure mapping)
| Layer | SinchaiSlot | Code |
|---|---|---|
| Connected products | Altivar Solar ATV320 drive on each pump: actuator (start/stop, motor selection for pump, mill and cutter) and meter (frequency, power, energy, faults) | `services/devices` |
| Edge control | our box, an ESP32 or a small Linux computer: holds the plan offline, unlock codes, water meter with the drive as its stand-in, groundwater limit and dry-run cut-off | `services/edge` (+ `firmware/`) |
| Apps, analytics, services | planner, groundwater limit, receipts, Saathi, phone channels, the pages | `services/*`, `apps/web` |

## Control path (deterministic)
forecast (P10/P50/P90) + bookings + loads + budget → MILP (HiGHS) → plan → MQTT `sinchai/<pump>/plan`
→ box at the pump → Modbus CMD/LFR to the drive → telemetry and water meter → `slot_completed` event →
receipt (hash-chained). No language model is on this path.

## Conversation path
channel adapter (IVR / WhatsApp / USSD / web) → Saathi → typed tools (role-checked, farmer-scoped) →
confirmation gate for money, water or energy → tool execution → trace store. The optional hosted LLM
only chooses tools and words; deterministic yes/no detection releases confirmed actions.

## Re-planning
Every 30 minutes or when the P50 forecast for the rest of the day moves by more than 15%; slots in
the next 60 minutes are frozen. Each change is explained in English and Hindi, and every affected
farmer is called with an honest message (if less water fits today, they are told and put first
tomorrow).

## After sundown and the next morning
The village does not end at 18:00. A field that has paid and got less than its water is rung the same evening and told when it goes on. One that never paid gives its place back once its last day has passed.
In the morning the open bookings move over with the hour they were promised, what is paid goes first, the soil water and the season's limit start from last evening, and the plan is
made again on the new forecast. Whoever was told no the day before is rung first about a free place. A restart of the server in the middle of a day puts bookings, receipts, plan and
clock back where they were ([decision 0023](decisions/0023-the-morning-after.md)). `make week` lets seven days run and writes down which promises were kept.

## One drive, three motors, batteries on the DC side
The drive's output feeds three interlocked contactors: K1 pump (configuration 0), K2 flour mill
(configuration 1), K3 chaff cutter (configuration 2). The drive runs in multimotor mode (CHM) and only
switches configuration at standstill. The edge runs the changeover: ramp stop, wait for RFR = 0 Hz, open
the present contactor and check its feedback contact, select the next configuration with control-word bits
12/13 and wait for CNFS, check all three read open, close the next one, restart. The controller makes these checks; the solar drive has no function for a contactor behind it. Battery packs charge
from the PV bus through their own DC MPPT charger, on spare sun only, never from the drive output.
Code: `services/devices/sinchai_devices/changeover.py`; decision record `docs/decisions/0009-changeover-retrofit-numbers.md`.

## When a part fails
| What fails | What happens | Test |
|---|---|---|
| The network | The controller keeps the day plan and the codes, runs what is paid, and sends the receipts later with the time the water ran | `test_link_down_keeps_pumping_and_receipts_arrive_later` |
| Power to the controller, in the middle of a run | The drive stops by itself. After the restart the plan and the metered volume are read from memory and the farmer gets the rest | `test_power_cut_in_the_middle_of_a_slot` |
| Power, after a fault or a stuck contactor | The reason is kept. Nothing starts when the power is back, also when the cause can no longer be seen, only after somebody has reset it | `test_a_trip_is_kept_through_a_power_cut` |
| Somebody set up the drive wrongly, or not at all | The controller reads the drive's settings before every start, starts nothing and names the wrong one | `test_a_drive_that_is_not_set_up_starts_nothing` |
| A contactor that sticks | Everything is switched off and stays off until somebody has looked | `test_stuck_contactor_stops_everything_until_someone_looks` |
| Somebody presses the emergency stop | The motor loses its power by wire. Nothing starts when the button is let go, only after somebody has reset it | `test_the_emergency_stop_holds_after_it_is_released` |
| The drive does not answer | After 10 seconds the controller says nothing on the cable either, so the drive's own timer stops the motor. It goes on when the drive answers and stands still | `test_a_board_that_no_longer_hears_the_drive_is_silent` |
| The well runs dry | The pump stops | `test_dry_well_and_drive_fault` |
| The controller's clock is lost | The clock chip gives the time back. Without the chip the pump stays off until the time is known | `test_no_clock_no_pumping` |
| The water meter stops counting | After 3 minutes the drive's estimate takes over, and the controller reports it | `test_the_water_meter_decides_what_is_billed` |
| Somebody sends the controller a false plan | It is refused, because the signature is wrong, and nothing changes | `test_only_signed_messages_start_anything` |
| The same message arrives twice, or the day is started again | No water, payment or receipt is counted twice | `test_nothing_doubles_when_messages_repeat_and_the_day_starts_again` |
| The planner finds no answer in time, or a gap in the forecast | A plain rule makes the day: due fields first, then the machines, inside the same limits | `test_a_village_never_gets_an_empty_day` |
| The database is busy or the connection drops | Tried again, then a clear "try again" and reading goes on | `test_a_long_lock_is_a_clean_503_and_reading_goes_on` |
| Somebody edits a receipt in the database | The receipt, the field and the old value are named | `test_the_original_value_is_shown_next_to_the_edit` |
| Many visitors at once | Served, or asked to wait; no visitor sees another's village | `test_a_crowd_arriving_at_once_is_served_or_asked_to_wait` |
| Nonsense sent to any route or tool | A plain message says what is wrong; the server goes on | `test_every_route_answers_odd_input_with_a_plain_4xx` |

The first eleven run on the real ESP32 firmware in an emulator, against the simulated drive.

## What has run, and what has not
| Part | Has run | Has not |
|---|---|---|
| Rules of the controller | In Python, and as the compiled ESP32 firmware in an emulator (`reports/firmware.json`) | On a board |
| Drive, contactors, water meter, buttons | As simulations, over Modbus | Any real one |
| Messages | Python controller and server over a real MQTT broker; the firmware over a serial line in the emulator | The firmware's Wi-Fi, its 4G modem and its TLS: compiled, never run |
| MQTT over TLS | The Python controller against a small TLS server in a test (`test_with_a_ca_certificate_it_talks_only_to_the_real_broker`) | Our own broker: it has no TLS port yet |

## Pumps with another maker's controller
This is step one ([drawing, parts, risks and test sheet](schneider/step-one.md)). The controller on the wall stays. Ours has a relay in its
remote-stop or float input to run the pump, an energy meter in the cable from the panels to see it, and a water meter that
decides what is billed and stops a dry pump. Booking, unlock codes, the groundwater limit and receipts work the same; fault
codes, the lowest speed and the mill need the Altivar Solar drive of step two.
Code: `services/devices/sinchai_devices/edge_kit.py` and `services/edge/firmware/include/old_controller.h`; the capability table is on `/drive` and `/rollout`.

## Runs anywhere
`docker compose up` brings up TimescaleDB+PostGIS, Redis, Mosquitto, the API, a Modbus drive
simulator, a box program talking to it over Modbus TCP and MQTT, and the web app. Without Docker,
SQLite and in-process simulators are used. No paid key is needed for anything.
