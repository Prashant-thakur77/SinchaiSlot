# Architecture

![The software plans, the controller at the pump decides](architecture.png)

## Layers (EcoStruxure mapping)
| Layer | SinchaiSlot | Code |
|---|---|---|
| Connected products | Altivar Solar ATV320 drive on each pump: actuator (start/stop/speed, motor selection for pump, mill and cutter) and meter (frequency, power, energy, faults) | `services/devices` |
| Edge control | SinchaiSlot Edge on ESP32 or Linux: holds the plan offline, unlock codes, drive-as-meter, budget and dry-run cut-off | `services/edge` (+ `firmware/`) |
| Apps, analytics, services | Surya Planner, Jal Prahari, Rasid, agents, channels, dashboards | `services/*`, `apps/web` |

## Control path (deterministic)
forecast (P10/P50/P90) + bookings + loads + budget → MILP (HiGHS) → plan → MQTT `sinchai/<pump>/plan`
→ edge controller → Modbus CMD/LFR to the drive → telemetry → drive-as-meter → `slot_completed` event →
Rasid receipt (hash-chained). No language model is on this path.

## Conversation path
channel adapter (IVR / WhatsApp / USSD / web) → Saathi → typed tools (role-checked, farmer-scoped) →
confirmation gate for money, water or energy → tool execution → trace store. The optional hosted LLM
only chooses tools and words; deterministic yes/no detection releases confirmed actions.

## Re-planning
Every 30 minutes or when the P50 forecast for the rest of the day moves by more than 15%; slots in
the next 60 minutes are frozen. Each change is explained in English and Hindi, and every affected
farmer is called with an honest message (if less water fits today, they are told and put first
tomorrow).

## One drive, three motors, batteries on the DC side
The drive's output feeds three interlocked contactors: K1 pump (configuration 0), K2 flour mill
(configuration 1), K3 chaff cutter (configuration 2). The drive runs in multimotor mode (CHM) and only
switches configuration at standstill. The edge runs the changeover: ramp stop, wait for RFR = 0 Hz, open
the present contactor and check its feedback, select the next configuration with control-word bits
12/13 and wait for CNFS, check all three read open, close the next one, restart. Battery packs charge
from the PV bus through their own DC MPPT charger, on spare sun only, never from the drive output.
Code: `services/devices/sinchai_devices/changeover.py`; decision record `docs/decisions/0009-changeover-retrofit-numbers.md`.

## When a part fails
| What fails | What happens | Test |
|---|---|---|
| The network | The controller keeps the day plan and the codes, runs what is paid, and sends the receipts later with the time the water ran | `test_link_down_keeps_pumping_and_receipts_arrive_later` |
| Power to the controller, in the middle of a run | The drive stops by itself. After the restart the plan and the metered volume are read from memory and the farmer gets the rest | `test_power_cut_in_the_middle_of_a_slot` |
| A contactor that sticks | Everything is switched off and stays off until somebody has looked | `test_stuck_contactor_stops_everything_until_someone_looks` |
| The drive does not answer | It is asked again every 30 seconds; nothing is counted as pumped meanwhile | `test_a_drive_that_does_not_run_is_tried_again` |
| The well runs dry | The pump stops | `test_dry_well_and_drive_fault` |
| The controller's clock is lost | The pump stays off until the time is known | `test_no_clock_no_pumping` |
| The same message arrives twice, or the day is started again | No water, payment or receipt is counted twice | `test_nothing_doubles_when_messages_repeat_and_the_day_starts_again` |
| The planner finds no answer in time, or a gap in the forecast | A plain rule makes the day: due fields first, then the machines, inside the same limits | `test_a_village_never_gets_an_empty_day` |
| The database is busy or the connection drops | Tried again, then a clear "try again" and reading goes on | `test_a_long_lock_is_a_clean_503_and_reading_goes_on` |
| Somebody edits a receipt in the database | The receipt, the field and the old value are named | `test_the_original_value_is_shown_next_to_the_edit` |
| Many visitors at once | Served, or asked to wait; no visitor sees another's village | `test_a_crowd_arriving_at_once_is_served_or_asked_to_wait` |
| Nonsense sent to any route or tool | A plain message says what is wrong; the server goes on | `test_every_route_answers_odd_input_with_a_plain_4xx` |

The first six run on the real ESP32 firmware in an emulator, against the simulated drive.

## Pumps with other controllers (Edge kit)
For pumps already installed with another vendor's controller, the Edge kit uses a relay on the
remote-stop or float input to run the pump, an energy meter or CT clamp to see it, and an optional pulse
flow meter. Booking, unlock codes, the groundwater cap and receipts work the same; speed control, fault
codes and the mill do not, and dry-run detection needs the flow meter.
Code: `services/devices/sinchai_devices/edge_kit.py`; the capability table is on `/drive` and `/rollout`.

## Runs anywhere
`docker compose up` brings up TimescaleDB+PostGIS, Redis, Mosquitto, the API, a Modbus drive
simulator, an edge controller talking to it over Modbus TCP and MQTT, and the web app. Without Docker,
SQLite and in-process simulators are used. No paid key is needed for anything.
