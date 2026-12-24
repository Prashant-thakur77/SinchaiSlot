# SinchaiSlot

**A solar pump given to one farmer in Bihar runs 250 to 400 hours a year. The farmer next door burns diesel.**

SinchaiSlot is ride-sharing for solar pumps: water rides first, and the empty seats go to the flour mill. Neighbours book
water with a missed call. The planner says yes only to fields the sun can finish. A Schneider Electric Altivar Solar drive runs the
pump and measures the water. Every run leaves a receipt.

| | |
|---|---|
| Live demo | https://sinchaislot.prashantthakur.dev |
| 90-second tour | https://sinchaislot.prashantthakur.dev/judge |
| Film | https://youtu.be/C9O-axQyVFM |
| Where we would start | Pusa block, Samastipur district, Bihar |
| Entry | Schneider Electric Yuva Yodha Energy Tech Hackathon 2026, Challenge 1: Sustainable Agriculture |

![One day at the pump, from the running app: the morning plan, a missed call, the new plan, the drive, the 13:40 cloud, the receipt](docs/img/one-day.gif)

## The problem
- 72% of Bihar's farmers buy water from somebody else's pump ([survey of 2019](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)).
- Diesel water cost ₹120 an hour in Chakhaji, Samastipur ([field paper](https://prod-qt-images.s3.amazonaws.com/indiawaterportal/import/sites/default/files/iwp2/catalysing_competitive_solar_irrigation_service_markets_rahul_banerjee_and_dheeraj_kumar_gupta_iwmi_akrsp.pdf)).
- Solar pumps given out one to a farmer run 250 to 400 hours a year. The same pump runs 1,000 to
  1,500 hours when its owner sells water ([India Forum](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)).
- Where owners do sell, they sell by the hour. The farmer pays the same under cloud, for less water: ₹4.83/m³ over the year (₹100 an hour).

## What changes
| In one year, one 5 HP pump | Owner's own land only | Sold by the hour | **SinchaiSlot** |
|---|---|---|---|
| Hours the pump runs in a year<br><sub>water only</sub> | 250 | 1,030 | **1,260** |
| Sun put to work<br><sub>of what the panels can give in a year</sub> | 8% | 37% | **57%** |
| What a farmer pays<br><sub>per m³; hired diesel pump ₹6.00 where the solar pump is not shared</sub> | ₹6.00 | ₹4.83 | **₹3.50** |
| Farmers' fields finished in time<br><sub>at least 95% of the water the field needed, from the sun</sub> | 0% | 65% | **81%** |
| Diesel not burned<br><sub>litres per hectare a year</sub> | 14 L | 65 L | **69 L** |
| Farmers save<br><sub>per hectare a year, against hired diesel water</sub> | ₹0 | ₹1,200 | **₹3,000** |
| The owner keeps<br><sub>cash a year after upkeep, helper and our fee; water on their own land not counted</sub> | ₹0 | ₹50,000 | **₹47,000** |

The middle of 28 simulated years for each way of running the pump. The villages are built from the logs of seven
real pumps in Samastipur, and run on the real weather of 2024 and 2025. Diesel per pump: about 1,100 L a year per pump,
758 to 1,516 L for diesel pumps of 30 down to 15 m³/h; about 3.0 tonnes of CO₂ a year per pump.

## How a day works
1. **Missed call.** The farmer rings and hangs up; it costs nothing. Saathi calls back in Hindi, Maithili, Bhojpuri or English, works out the
   water the crop needs (FAO-56) and offers a time and a price.
2. **A promise that can be kept.** The planner offers a time only if the sun can finish the field. 97% of the fields it promised were finished in time.
3. **The drive runs and measures.** The Altivar Solar drive starts the pump. Its speed and power give the cubic metres. When a cloud
   comes the day is planned again, and every farmer whose time moves gets a call.
4. **Spare sun works.** The same drive switches to the flour mill and the chaff cutter, one motor at a time.
5. **A receipt for every run.** Water, energy, price and diesel saved, chained so that a changed receipt shows.

![The software plans, the controller at the pump decides: people, server, and the controller with the Altivar Solar drive](docs/architecture.png)

## Can you trust the numbers?
**We tested the simulation on real pumps first.** Seven sellers in one Samastipur village logged their hours from April 2017 to March 2018.
We gave the simulation their land, their buyers and that year's sun and rain. One number was fitted, to the total only.

| Pump | Hours sold, seller's log | Hours sold, simulated | Difference |
|---|---|---|---|
| 1 | 791 | 914 | +16% |
| 2 | 887 | 921 | +4% |
| 3 | 1,418 | 1,145 | -19% |
| 4 | 1,083 | 938 | -13% |
| 5 | 1,124 | 1,074 | -4% |
| 6 | 814 | 976 | +20% |
| 7 | 646 | 803 | +24% |

Correlation 0.90, average error 14%. A second check was not fitted at all: 249 hours for the owner's land only (published: 250 to 400) and 1,035 when sold by the hour (sellers' logs: 966 on average).

**We compared with what people do today,** not with nothing: the owner's land only, and water sold by the hour.

**We opened the comparison years last.** The planner and the forecast were set on 2022 and 2023. The solar forecast has 35% lower error than using yesterday's sun, on 2024 and 2025.

**We check it against the real sky, up to yesterday.** Three weather services say each evening what sun to expect; our model turns that into water.
On 206 days of 2026, none of them used for the fit, the sun gave at least our dim-day figure on 88%. The middle figure was off by
20 m³ a day; guessing "the same as yesterday" was off by 27 m³. The home page shows today and the last 30 days, misses included (`make sky`).

**We changed the assumptions.** What the owner keeps when one of them is wrong:

| If this is different | Fields finished | Sun used | The owner keeps |
|---|---|---|---|
| **As published** | **81%** | **57%** | **₹47,000** |
| Smaller group: 3 ha and 17 farmers | 67% | 34% | ₹18,000 |
| No machines: water only | same | less | ₹23,000 |
| Farm power arrives: 75% of buyers gone | 95% | 45% | ₹29,000 |
| Farm power arrives: 50% of buyers gone | 89% | 49% | ₹36,000 |
| Breakdowns: works 80% of days | 73% | 49% | ₹37,000 |
| Groundwater under stress: critical block | 67% | 50% | ₹38,000 |
| Water price: ₹3.00 per m³ | same | same | ₹38,000 |
| Grain: 15 kg a day at the mill | 81% | 52% | ₹40,000 |
| Mill price: ₹1.00 a kg | same | same | ₹41,000 |
| Breakdowns: works 90% of days | 78% | 53% | ₹42,000 |
| Farm power arrives: 25% of buyers gone | 85% | 55% | ₹43,000 |
| Worse forecast: forecast error 0.6 | 80% | 56% | ₹46,000 |
| Groundwater under stress: semi-critical block | 81% | 57% | ₹47,000 |
| Worse forecast: forecast error 0.2 | 81% | 58% | ₹47,000 |
| Mill price: ₹2.70 a kg | same | same | ₹52,000 |
| Water price: ₹4.00 per m³ | same | same | ₹56,000 |
| Grain: 85 kg a day at the mill | 81% | 67% | ₹60,000 |
| More demand: every irrigation of every field asked here | 56% | 66% | ₹61,000 |
| Battery charging: 6 battery packs a day | 81% | 81% | ₹69,000 |

**We tested the yes.** 0 of 303 sentences that were not a yes led to a booking, in four languages, on first contact with the sentences. It understood 92 of 134 real yeses at once and asked the others again. On 204 full test conversations it got 98.5% right with
0 wrong bookings, after fixes from a first run that is kept in `reports/evals.json`.

**We ran the controller.** The real ESP32 firmware runs in an emulator against the simulated drive (`make firmware-evidence`):
- With no clock the pump stays off.
- An unpaid slot does not run; a code works once; the pump stops at the booked volume.
- With the link down the paid slot still runs, and its receipt is sent on reconnect with the time the water ran.
- When the board loses power in mid-slot the drive stops itself; the plan and the metered volume are read from flash and the farmer gets the rest.
- Slots of the same farmer that follow each other are one run and one receipt.
- Control: on the drive's factory setting the same power cut leaves an SLF1 fault.

<details><summary>All 19 rules it passed</summary>

- The groundwater budget stops the pump even inside a paid slot.
- A dry well stops the pump.
- A full 24-slot day plan is accepted, an older version is ignored, and a payment survives a re-plan.
- Water, flour mill and chaff cutter share one drive in one day: 0 Hz, open, check, select, check, close, check, start. Never two contactors closed, and one total for each machine.
- A water slot nobody has paid for gives its sun to the mill; when the farmer enters the code the pump takes over.
- The mill stops at its energy for the day, also with the link down, and for the rest of its slot when the sun is too weak to grind.
- After a power cut the caps and the day's energy are read from flash, all contactors are open, and the mill gets only the rest.
- A contactor that sticks or does not close stops everything with all coils off; nothing starts until someone resets it.
- A drive that does not start, or stops by itself, is started again every 30 seconds.
- A stop command stops the machine and keeps it off until reset_fault, also in the middle of a changeover.
- The battery charger is enabled only at full speed or with the drive stopped and nothing to run.
- A pump wired straight to the drive is run without a changeover, and mill hours are ignored.
- Bad JSON, missing fields, wrong types, unknown commands and oversized plans are ignored: the pump keeps running and the board does not restart.

</details>

## What it does not do
- The planner does not pump more water. A metered pump with the same machines and a simple queue pumps 1.7% more. What planning changes is who can rely on it: 81% of fields finished in time against 76%, more in 28 of 28 village-years, and 3% left half watered against 9%.
- An owner who already sells water by the hour does not get rich on this. At ₹3.50 per m³ they keep about ₹47,000 a year against ₹50,000 today, before the cost of the kit; the two are equal at ₹3.70. The gain goes to the farmers, and to owners whose pump waters only their own land today.
- Peak weeks stay short: 17% of requests get no solar water and go to a diesel pump (22% when water is sold by the hour).
- The solar forecast is worth little over planning on yesterday's sun: it finishes no more fields and the mill grinds 8% more flour. Even a perfect forecast would add only 0.3 points of finished fields.
- Cheap farm power is the biggest risk. If half of the buyers get their own connection the owner keeps about ₹36,000 a year. We would start where there is no farm line yet.
- It has not run in a village. The farmers, the drive and the phone line in the demo are simulated.

## What it costs, and who earns
| | |
|---|---|
| Kit for a pump that already stands there | about ₹1,46,000 with 18% GST, [part by part](docs/schneider/design-pack.md) |
| Water | ₹3.50/m³ (₹105 for an hour in full sun); 42% cheaper than diesel per m³, 12% to 67% across diesel pumps of 15 to 30 m³/h and the two published prices |
| The owner keeps | about ₹47,000 a year in cash; about ₹50,000 when the owner sells by the hour; nothing when the pump waters only the owner's land |
| The kit is paid back in | 3.1 years for an owner whose pump waters only their own land today |
| Without a mill or a cutter | about ₹23,000 a year from water alone |
| If a group hires an operator | a hired Saur Mitra earns about ₹2,000 a month and the group keeps about ₹31,000 a year |
| Our fee | ₹500 a month, flat, per pump |

Farmers save about ₹3,000 per hectare a year against hired diesel water. At ₹3.70/m³ an owner earns the same as by selling hours, so an owner who already sells water gains little and the farmers gain most.

## Water and carbon
Cheaper water can empty a well, so the cap comes first. 138 mm a year from the solar pump, inside the 234 mm the cap allows in a safe block. Two of the district's 20 blocks are critical and four
semi-critical ([CGWB, 2025](https://www.jalshakti-dowr.gov.in/static/uploads/2025/11/711d8d476bbf498cd90f8038e7371227.pdf)); there the cap is cut and the planner refuses bookings above it. No field gets
more than its crop needs. CO₂ counts only the diesel that was not burned.

## Why the Altivar Solar drive
| The drive | What SinchaiSlot does with it |
|---|---|
| Finds the best working point of the panels by itself | The pump gives water from early morning, without a battery |
| Reports speed and power over Modbus | The meter: both give the flow through the pump curve |
| Holds settings for several motors | One drive for the pump, the mill and the cutter, changed over at standstill through interlocked contactors |
| Reports fault codes | The Copilot tells the operator what to check, from the drive's manual |
| Stops by itself when the controller goes silent | No pump runs away when the network or the board fails |

The voltages, currents, fuses, wiring and parts are worked out in the [design pack](docs/schneider/design-pack.md); each limit has its page in
Schneider's manual. A pump with another maker's controller can join with a relay and an energy meter, without the mill.

## Run it
```bash
docker compose up --build    # web on :3000, API on :8000, a simulated drive on Modbus :5020
make test                    # Python tests, then the browser tests
make proof                   # the yearly comparison, about half an hour
make evals                   # conversations, the yes test, the optimiser
make firmware-evidence       # the controller rules on the emulated ESP32
make publish                 # README, deck and numbers from the files above
```
No key or account is needed. Without Docker: `uv sync -p 3.12`, `make api`, and in `apps/web`: `pnpm install && pnpm dev`.

## Where things are
| Part | Folder |
|---|---|
| Forecast, crop water, promises, day plan | `services/planner` |
| Groundwater cap | `services/jalprahari` |
| Altivar register map, drive simulator, three-motor changeover, design pack | `services/devices`, `docs/schneider` |
| Controller: Python and ESP32 firmware | `services/edge` |
| Receipts, audit, pump passport | `services/rasid` |
| Assistant, operator's helper, accounts, API | `services/api` |
| Phone line, WhatsApp, USSD, speech, with simulators | `services/channels`, `services/speech` |
| Yearly comparison and the check against real pumps | `services/sim` |
| Web app | `apps/web` |
| Why things are the way they are | `docs/decisions` |

More: [the plan for the first pump](docs/pilot.md), [architecture](docs/architecture.md), [planner](docs/optimiser.md), [agents](docs/agents.md), [data](docs/data.md),
[messages between controller and platform](docs/edge-protocol.md).

## Real, simulated, assumed
- **Real:** sun and weather (NASA POWER, 2016 to 2025), archived forecasts (ECMWF, GFS, ICON), today's forecast and the satellite's sunlight
  (Open-Meteo, refreshed every hour), Sentinel-2 images, the seven pumps' logs, prices with a source.
- **Simulated:** who asks for water on which day, the pump, the drive, the phone line.
- **Assumed:** 51 values we found no source for, each marked with its reason in `packages/schemas/sinchai_schemas/constants.yaml`.
- **To check before a field trial:** Altivar registers without a published address (SPD, NPR, PVSA, LDCA, LITR, GPPT, GPTT, SLFV, PVLD, PVLT, PVCS, PCQ1-PCQ5, PCP1-PCP5, JAMS, DC_BUS_VOLTAGE, SOLAR_POWER, MPPT_STATE; never read), fault codes without a
  confirmed number (SCF2, TSF), a vendor quote for the kit, today's diesel and mill prices, and our Maithili and Bhojpuri
  sentences with a native speaker.
