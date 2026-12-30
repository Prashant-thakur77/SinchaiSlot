# SinchaiSlot

**Ride-sharing for solar pumps. It says yes only when the sun can finish your field.**

A farmers' group in Samastipur, Bihar, had a solar pump. In a whole year it ran 72 hours. The pumps around it, the same size, ran 487 to 866. The sun was
the same. What was missing was somebody who earns when a field is watered ([field paper](https://prod-qt-images.s3.amazonaws.com/indiawaterportal/import/sites/default/files/iwp2/catalysing_competitive_solar_irrigation_service_markets_rahul_banerjee_and_dheeraj_kumar_gupta_iwmi_akrsp.pdf), p. 7) and, we think, somebody who knows whose field comes next.

With SinchaiSlot neighbours book water with a missed call. They hear yes only if the sun can finish the field, and no while there is still time to hire another pump. When a cloud
comes, everybody whose time moves gets a call. Every run leaves a receipt, and whoever runs the pump earns from every cubic metre. We begin with a small box beside the controller on the wall. Later a
Schneider Electric Altivar Solar drive can run the pump, a flour mill and a chaff cutter: water rides first, and the empty seats go to the mill.

| | |
|---|---|
| Live demo | https://sinchaislot.prashantthakur.dev |
| 90-second tour | https://sinchaislot.prashantthakur.dev/judge |
| Film | https://youtu.be/C9O-axQyVFM (its figures come from an earlier test; the current ones, from a stricter test, are on the [proof page](https://sinchaislot.prashantthakur.dev/lab)) |
| Where we would start | Pusa block, Samastipur district, Bihar |
| Entry | Schneider Electric Yuva Yodha Energy Tech Hackathon 2026, Challenge 1: Sustainable Agriculture |

![One day at the pump, from the running app: the morning plan, a missed call, the new plan, the drive, the cloud, the receipt](docs/img/one-day.gif)

We did not pick a good day. This is the dry day of 2024 and 2025 that lost the most water to a cloud the forecast had missed.

## The problem
- 72% of Bihar's farmers buy water from somebody else's pump ([survey of 2019](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)). From a hired diesel pump it cost ₹120 an hour in
  Chakhaji, Samastipur, in 2016 to 2018 ([field paper](https://prod-qt-images.s3.amazonaws.com/indiawaterportal/import/sites/default/files/iwp2/catalysing_competitive_solar_irrigation_service_markets_rahul_banerjee_and_dheeraj_kumar_gupta_iwmi_akrsp.pdf)). So two in three wheat growers in Bihar water only once or twice ([1,440 farmers](https://ageconsearch.umn.edu/record/344383)).
- A missed watering costs more than the water: one more watering of wheat brings 0.45 t more a hectare, about ₹115 a kattha, for about ₹47 of our water ([survey of 7,649 growers](https://ageconsearch.umn.edu/record/315022)).
- Solar pumps stand still. The small ones that Bihar gave out one to a farmer run 250 to 400 hours a year ([India Forum](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)).
- Owners who sell water mostly sell it by the hour. The farmer pays the same under cloud, for less water, and an hour is no promise that the field will be finished.
- None of the sellers in the field paper knew what the pump earned them. Its authors ask for an app that records every watering (p. 13).

## What changes
| In one year, one 5 HP pump | Owner's own land only | Sold by the hour | **SinchaiSlot** |
|---|---|---|---|
| Hours the pump runs in a year<br><sub>water only</sub> | 210 | 1,110 | **1,300** |
| Sun put to work<br><sub>of what the panels can give in a year, by water alone</sub> | 7% | 39% | **41%** |
| What a farmer pays<br><sub>per m³; hired diesel pump ₹6.00 where the solar pump is not shared</sub> | ₹6.00 | ₹4.83 | **₹4.00** |
| Farmers' fields finished in time<br><sub>at least 95% of the water the field needed, from the sun</sub> | 0% | 82% | **92%** |
| Diesel not burned<br><sub>litres per hectare a year, only on fields that buy water</sub> | 0 L | 57 L | **60 L** |
| Farmers save<br><sub>per hectare a year, against hired diesel water</sub> | ₹0 | ₹1,300 | **₹2,400** |
| The owner keeps, from water alone<br><sub>cash a year after upkeep and our fee; water on their own land not counted. At the hourly seller's average price ours would leave ₹54,000</sub> | ₹0 | ₹59,000 | **₹37,000** |
| The owner keeps, with a mill and a cutter as well<br><sub>for about ₹3,42,000 of equipment, a helper paid</sub> | – | ₹81,000 | **₹62,000** |

The middle of 28 simulated years for each way of running the pump, in villages built from the logs of seven real pumps, on the real weather of 2024 and 2025.
Where the pump stood still before, the 103 families around one pump pay about ₹40,000 a year less than for hired diesel water. Over a pump that already sells by the hour the gain in diesel is small, 42 L a year; a pump that waters only its owner's land saves its neighbours nothing.

**The three rules make the difference.** Finish the field that has started. Then water the one that dries out first. Say no at once when the sun is short. With the same mill and cutter for everybody,
a plain queue finishes 87% of fields, the three rules kept in a notebook 93%, and SinchaiSlot 92%.

**So the notebook is right, and SinchaiSlot is the person who keeps it:** who answers at five in the morning, in four languages, tells each farmer a time, calls again when the cloud comes, and counts the
water. A year brings about 340 requests and 210 new plans because of the sky; for a person that would be some 130 hours, and our fee of ₹6,000 comes to ₹47 for each of them. A group that has such a person gets [the board](docs/img/pump-board.png) and the rules from us for nothing.

[All results](docs/results.md): by field, by area and by water, for small and big groups, in good and poor years.

## How a day works
1. **Missed call.** The farmer rings and hangs up; it costs nothing. Saathi calls back in Hindi, Maithili, Bhojpuri or English, works out the
   water the crop needs (FAO-56) and offers a time and a price for the field, in kattha.
2. **A promise that can be kept, or a clear no.** A field gets a yes only if the sun can finish it before the crop needs the water, inside the
   groundwater cap. Everyone else hears no at once, with the reason and, when another pump can finish in time, its hours and its price. When a place becomes free we call.
   99% of the fields it promised were finished in time.
3. **The pump runs, the water is counted.** A meter on the pipe counts the cubic metres. The Altivar Solar drive's speed, or the power meter of step one,
   gives the same figure a second time, and stands in when the meter is silent. When a cloud comes the day is planned again, and every farmer whose time moves gets a call.
4. **Spare sun works.** The same drive switches to the flour mill, or to the chaff cutter when the sun is too weak for the mill, one motor at a time.
5. **A receipt for every run.** Water, energy, price and diesel saved, chained so that a changed receipt shows. Whoever says the field stayed dry is
   written down first, with what the meter counted, and the operator or the owner rings back.

![Who pays whom, what the server does, and what stands at the pump: step one beside the old controller, step two with the Altivar Solar drive](docs/architecture.png)

## Can you trust the numbers?
- **Real pumps first.** We gave the simulation the land, the buyers and the weather of seven real pumps. Hours sold by 7 real pumps in 2017-18: correlation 0.88, average error 13%, worst 22%.
- **Other years.** The rules and the forecast were set on 2022 and 2023, and the comparison runs on 2024 and 2025.
- **A real weather station.** The observatory at Pusa measured less thirst in the air than our weather data, 3.5 mm a day over 2017-18; at its level we finish 90.5% of fields instead of 92.0%, the queue 85.5% instead of 86.3%, and 8% less diesel is saved.
- **The yes.** 0 of 303 sentences that were not a yes led to a booking, in four languages, on first contact with the sentences. After a no, 114 of 130 answers by a writer who had seen no rule were understood at the first try, and nobody was asked for a pump without a clear yes.
- **A week, live.** With farmers we made up, the app itself ran for seven days in a row, with evening calls, new mornings and one restart of the server: 14 of 15 promises kept on the day the farmer was told.
- **The controller.** The real ESP32 firmware passes 46 rules in an emulator against the simulated drive: with the link down, after a power cut, after the emergency stop.
- **Our own assumptions.** We changed them one by one, and [show what is left](docs/results.md#can-you-trust-the-numbers) when each is wrong.

## What it does not do
- It has not run in a village. The farmers, the drive and the phone line in the demo are simulated.
- Step one lives on its buyers. With every buyer from the first day it is paid back in 1.6 years; with half of them in 3.9 years, and if an operator takes a quarter of the sales as well, in 17.3 years. Against the notebook it is never paid back.
- Cheap farm power is the biggest risk. The state counts 7.76 lakh farm connections at ₹0.55 a unit, and 1,408 of 1,555 planned farm lines are built (its own page, without a date). If half of the buyers get their own connection the owner keeps about ₹45,000 a year. We would start only where no farm line is in reach.
- Two complaints of today's buyers stay. Vegetables want water in the evening, and without a tank no solar pump gives any. And the loose pipe from the outlet to the field loses water that the farmer has paid for, because the meter stands at the pump (field paper, p. 13). The pilot counts both.
- A small group needs no planner. With 3 ha and 17 families a plain queue finishes 100% of fields and we 96%, and water alone does not cover the upkeep. Our rules finish more fields from about 13 ha on.
- The rules do the work, and a notebook can keep them: 93% of fields finished against our 92%, and no fee. We are the person who keeps it. A village that has one should take the notebook.

[11 more things we found out against ourselves](docs/results.md#what-we-found-out-against-ourselves).

## What it costs, and who earns
Nobody has to begin with the big kit.

| | What | Price | What it brings |
|---|---|---|---|
| Before any kit | A mechanical water meter that needs no power, a phone, a notebook and [the board](docs/img/pump-board.png) | about ₹16,000, [meter, fittings, plumber](docs/schneider/first_kit.yaml) | The three rules, kept by hand |
| **Step one** | Our controller beside the one on the wall: it says when that one may run, counts the water and stops a dry pump. No new drive | about ₹60,000 with 18% GST, [drawing, risks, test sheet and parts](docs/schneider/step-one.md) | Bookings by phone, a receipt for every run, a plan that follows the sky |
| **Step two** | The Altivar Solar drive in place of the old controller, with a flour mill and a chaff cutter | about ₹3,04,000 more, [part by part](docs/schneider/design-pack.md) | The spare sun earns; one drive looks after three motors |

The farmer pays ₹4.00/m³ (₹120 for an hour in full sun). The owner keeps about ₹37,000 a year from water alone, or about ₹62,000 a year in cash with both steps, and pays us ₹500 a month, flat, per pump.
With every buyer from the first day step one is paid back in 1.6 years, with half of them in 3.9 years.
[Every price, every way to run the pump, and what happens when buyers come slowly](docs/money.md).

## Water and carbon
Cheaper water can empty a well, so every pump has a limit: what the ground can give its fields, or what they drew the year before. In a critical block we do not start, and we begin with
[the stricter limit](docs/money.md#water-and-carbon). CO₂ counts only the diesel that was not burned: about 2.6 tonnes of CO₂ a year per pump.

## Why the Altivar Solar drive
| The drive | What SinchaiSlot does with it |
|---|---|
| Finds the best working point of the panels by itself | The pump gives water from early morning, without a battery |
| Reports speed and power over Modbus | A second water meter: both give the flow through the pump curve, which checks the meter on the pipe and stands in for it |
| Holds settings for several motors | One drive for the pump, the mill and the cutter, changed over at standstill through interlocked contactors |
| Reports fault codes | The operator app says what to check, from the drive's manual |
| Stops by itself when the controller goes silent | No pump runs away when the network or the board fails |

The voltages, currents, fuses, wiring and parts are worked out in the [design pack](docs/schneider/design-pack.md); each limit has its page in
Schneider's manual. With another maker's controller (step one) a relay in its remote-stop input and an energy meter take the drive's place: the pump is watched and counted, and there is no second motor.

## Run it
```bash
docker compose up --build    # web on :3000, API on :8000, a simulated drive on Modbus :5020
make test                    # Python tests, then the browser tests
make proof                   # the yearly comparison, about half an hour
make evals                   # conversations, the yes test, the optimiser
make firmware-evidence       # the controller rules on the emulated ESP32
make publish                 # README, deck and numbers from the files above
```
**The missed call with a real voice:** put a [Sarvam AI](https://www.sarvam.ai) key into `.env` as `SARVAM_API_KEY`, then `make voice-check` and `make call`. [How the call works, and on a phone](docs/voice-call.md).

**A real small pump that runs the booking:** two ESP32 boards on the table, `make bench-usb`; `make bench-replay` rehearses it without them. [How to build, load and show it](docs/bench.md).

The first start builds everything, then the API takes about a minute to fill the demo. No key or account is needed. If a port is taken: `WEB_PORT=3100 API_PORT=8100 docker compose up`. Without Docker: `uv sync -p 3.12`, `make api`, and in `apps/web`: `pnpm install && pnpm dev`. Two settings matter then: `DATABASE_URL` (a local SQLite file by default) and `API_INTERNAL_URL`, where the web looks for the API (`http://localhost:8000` by default). [.env.example](.env.example) explains the others.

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
[messages between the box and the server](docs/edge-protocol.md).

## Real, simulated, assumed
- **Real:** sun and weather (NASA POWER, 2016 to 2025), archived forecasts (ECMWF, GFS, ICON), today's forecast and the satellite's sunlight
  (Open-Meteo, refreshed every hour), Sentinel-2 images, the seven pumps' logs, prices with a source.
- **Simulated:** who asks for water on which day, the pump, the drive, the phone line.
- **Assumed:** 59 values we found no source for, each marked with its reason in `packages/schemas/sinchai_schemas/constants.yaml`.
- **To check before a field trial:** Altivar registers without a published address (SPD, NPR, PVSA, LDCA, LITR, GPPT, GPTT, SLFV, PVLD, PVLT, PVCS, PCQ1-PCQ5, PCP1-PCP5, JAMS, DC_BUS_VOLTAGE, SOLAR_POWER, MPPT_STATE; never read), fault codes without a
  confirmed number (SCF2, TSF), whether the controllers on the walls in Bihar have an input for a remote stop, on which step one stands, a vendor quote for the kit, today's diesel and mill prices, and our Maithili and Bhojpuri
  sentences with a native speaker.
