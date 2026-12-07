# Architecture

![architecture](architecture.png)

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
