# SinchaiSlot

**A solar pump given to one farmer in Bihar runs 250 to 400 hours a year. The farmer next door burns diesel.**

SinchaiSlot is ride-sharing for solar pumps: water rides first, and the empty seats go to the flour mill. Neighbours book
water with a missed call. The planner says yes only to fields the sun can finish. A Schneider Electric Altivar Solar drive runs the
pump and checks the water meter. Every run leaves a receipt.

| | |
|---|---|
| Live demo | https://sinchaislot.prashantthakur.dev |
| 90-second tour | https://sinchaislot.prashantthakur.dev/judge |
| Film | https://youtu.be/C9O-axQyVFM |
| Where we would start | Pusa block, Samastipur district, Bihar |
| Entry | Schneider Electric Yuva Yodha Energy Tech Hackathon 2026, Challenge 1: Sustainable Agriculture |

![One day at the pump, from the running app: the morning plan, a missed call, the new plan, the drive, the cloud, the receipt](docs/img/one-day.gif)

## The problem
- 72% of Bihar's farmers buy water from somebody else's pump ([survey of 2019](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)).
- Diesel water cost ₹120 an hour in Chakhaji, Samastipur ([field paper](https://prod-qt-images.s3.amazonaws.com/indiawaterportal/import/sites/default/files/iwp2/catalysing_competitive_solar_irrigation_service_markets_rahul_banerjee_and_dheeraj_kumar_gupta_iwmi_akrsp.pdf)).
- Solar pumps given out one to a farmer, small ones of 2 to 3 kW, run 250 to 400 hours a year. Bigger ones of 5 to 6 HP, whose owners laid pipe
  and sell water to their neighbours, run 1,000 to 1,500 hours ([India Forum](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)).
- Those owners mostly sell by the hour. The farmer pays the same under cloud, for less water: ₹4.83/m³ over the year (₹100 an hour). Nobody says beforehand
  whether the field will be finished.

## What changes
| In one year, one 5 HP pump | Owner's own land only | Sold by the hour | **SinchaiSlot** |
|---|---|---|---|
| Hours the pump runs in a year<br><sub>water only</sub> | 250 | 1,030 | **1,260** |
| Sun put to work<br><sub>of what the panels can give in a year</sub> | 8% | 37% | **57%** |
| What a farmer pays<br><sub>per m³; hired diesel pump ₹6.00 where the solar pump is not shared</sub> | ₹6.00 | ₹4.83 | **₹4.00** |
| Farmers' fields finished in time<br><sub>at least 95% of the water the field needed, from the sun</sub> | 0% | 65% | **81%** |
| Diesel not burned<br><sub>litres per hectare a year</sub> | 14 L | 65 L | **69 L** |
| Farmers save<br><sub>per hectare a year, against hired diesel water</sub> | ₹0 | ₹1,200 | **₹2,400** |
| The owner keeps<br><sub>cash a year after upkeep, helper and our fee; water on their own land not counted</sub> | ₹0 | ₹50,000 | **₹56,000** |

The middle of 28 simulated years for each way of running the pump. The villages are built from the logs of seven
real pumps in Samastipur, and run on the real weather of 2024 and 2025. Diesel not burned: about 1,100 L a year per pump,
758 to 1,516 L for diesel pumps of 30 down to 15 m³/h, which is about 3.0 tonnes of CO₂ a year per pump. Of this, 62 L a year more than a pump that already sells by the hour (0.2 t of CO₂), 900 L more than one that waters only its owner's land (2.4 t).

**Is it the planning, or only the mill?** We gave the other sellers the same mill and cutter:

| Same pump, same mill, same cutter | Sold by the hour | Sold per m³, whoever asks first | **SinchaiSlot** |
|---|---|---|---|
| Farmers' fields finished in time<br><sub>at least 95% of the water the field needed, from the sun</sub> | 65% | 76% | **81%** |
| Fields left half watered<br><sub>these farmers still have to hire a diesel pump</sub> | 10% | 9% | **3%** |
| What a farmer pays<br><sub>per m³ of solar water</sub> | ₹4.83 | ₹4.00 | **₹4.00** |
| A farming family saves<br><sub>a year, against hired diesel water</sub> | ₹190 | ₹360 | **₹350** |
| The owner keeps<br><sub>cash a year after upkeep, helper and our fee</sub> | ₹73,000 | ₹44,000 | **₹56,000** |

An hourly seller with a mill earns the most. With us that money stays with the farmers: about ₹350 a year for a family that buys water, 102 families to a pump, against
about ₹190 when the water is sold by the hour. And more of them get the water they were promised.

**So this is who we would start with:** pumps that belong to a group (a farmer producer company, a women's group, a state programme), and owners
whose pump waters only their own land today.

## How a day works
1. **Missed call.** The farmer rings and hangs up; it costs nothing. Saathi calls back in Hindi, Maithili, Bhojpuri or English, works out the
   water the crop needs (FAO-56) and offers a time and a price for the field, in kattha.
2. **A promise that can be kept, or a clear no.** A field gets a yes only if the sun can finish it before the crop needs the water, inside the
   groundwater cap. Everyone else hears no at once, with the price of the nearest diesel pump, and gets a call when a place becomes free.
   97% of the fields it promised were finished in time.
3. **The drive runs, the water is counted.** The Altivar Solar drive starts the pump and a meter on the pipe counts the cubic metres. The
   drive's speed gives the same figure a second time, and stands in when the meter is silent. When a cloud comes the day is planned again, and every farmer whose time moves gets a call.
4. **Spare sun works.** The same drive switches to the flour mill, or to the chaff cutter when the sun is too weak for the mill, one motor at a time.
5. **A receipt for every run.** Water, energy, price and diesel saved, chained so that a changed receipt shows.

![The software plans, the controller at the pump decides: people, server, and the controller with the Altivar Solar drive](docs/architecture.png)

## Can you trust the numbers?
**We tested the simulation on real pumps first.** Seven sellers in one Samastipur village logged their hours in 2017-18.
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

Correlation 0.90, average error 14%. But the plain rule "so many hours for a hectare" does as well for the year's hours: average error 9%, correlation 0.91. So this
table shows that the simulation is not far off, and no more. A second check: a pump that waters only its owner's land runs 249 hours in the
simulation, and 250 to 400 in the published figures, to which nothing was fitted. The real test is the first season, and
[what it should show](docs/pilot.md) is written down already.

**The app runs the rule we tested.** The yes or no on the phone, the cloud rule and the price come from the code of the comparison. The village in the app
is smaller than the seven real ones: 50 households at each of three pumps.

**We compared with what people do today,** not with nothing: the owner's land only, and water sold by the hour.

**We opened the comparison years last.** The planner and the forecast were set on 2022 and 2023. The solar forecast has 35% lower error than using yesterday's sun, on 2024 and 2025.

**We check it against the real sky, up to yesterday.** Three weather services say each evening what sun to expect; our model turns that into water.
On 206 days of 2026, none of them used for the fit, the sun gave at least our dim-day figure on 88%. The middle figure was off by
20 m³ a day; guessing "the same as yesterday" was off by 27 m³. The home page shows today and the last 30 days, misses included (`make sky`).

**We changed the assumptions.** What the owner keeps when one of them is wrong:

| If this is different | Fields finished | Sun used | The owner keeps |
|---|---|---|---|
| **As published** | **81%** | **57%** | **₹56,000** |
| Smaller group: 3 ha and 17 farmers | 65% | 34% | ₹20,000 |
| No machines: water only | same | less | ₹32,000 |
| Farm power arrives: 75% of buyers gone | 95% | 45% | ₹32,000 |
| Water price: ₹3.00 per m³ | same | same | ₹38,000 |
| Farm power arrives: 50% of buyers gone | 89% | 49% | ₹41,000 |
| Groundwater under stress: critical block | 67% | 50% | ₹44,000 |
| Breakdowns: works 80% of days | 73% | 49% | ₹45,000 |
| Water price: ₹3.50 per m³ | same | same | ₹47,000 |
| Grain: 15 kg a day at the mill | 81% | 52% | ₹49,000 |
| Mill price: ₹1.00 a kg | same | same | ₹50,000 |
| Breakdowns: works 90% of days | 78% | 53% | ₹50,000 |
| Farm power arrives: 25% of buyers gone | 85% | 55% | ₹51,000 |
| Worse forecast: forecast error 0.6 | 80% | 56% | ₹55,000 |
| Groundwater under stress: semi-critical block | 81% | 57% | ₹56,000 |
| Worse forecast: forecast error 0.2 | 81% | 58% | ₹56,000 |
| Mill price: ₹2.70 a kg | same | same | ₹61,000 |
| Grain: 85 kg a day at the mill | 81% | 67% | ₹69,000 |
| More demand: every irrigation of every field asked here | 56% | 66% | ₹74,000 |
| Battery charging: 6 battery packs a day | 81% | 81% | ₹79,000 |

**We tested the yes.** 0 of 303 sentences that were not a yes led to a booking, in four languages, on first contact with the sentences. It understood 92 of 134 real yeses at once and asked the others again. On 204 full test conversations it got 99.0% right with
0 wrong bookings, after fixes from a first run that is kept in `reports/evals.json`.

**We ran the controller.** The real ESP32 firmware runs in an emulator against the simulated drive (`make firmware-evidence`):
- With the link down the paid slot still runs, and its receipt is sent on reconnect with the time the water ran.
- When the board loses power in mid-slot the drive stops itself; the plan and the metered volume are read from flash and the farmer gets the rest.
- Water, flour mill and chaff cutter share one drive in one day: 0 Hz, open, check, select, check, close, check, start. Never two contactors closed, and one total for each machine.
- Mill and cutter start only after somebody at the machine pressed the ready button and the horn sounded for 5 seconds; a press is good for one run and for 15 minutes.
- After the emergency stop is released nothing starts until somebody resets it, and a machine that stops by itself is held too.
- A board that no longer hears the drive sends one stop and is silent, so that the drive stops itself; it goes on only from a stopped drive.
- The water meter decides what is billed; when it is silent for 3 minutes the drive's estimate takes over, and a difference of more than 20% is reported.
- Plans, resets and the time are taken only with the right signature, for this pump and not an old one again; a stop needs none.

<details><summary>The other 20 of the 28 rules it passed</summary>

- With no clock the pump stays off.
- An unpaid slot does not run; a code works once; the pump stops at the booked volume.
- Slots of the same farmer that follow each other are one run and one receipt.
- Control: on the drive's factory setting the same power cut leaves an SLF1 fault.
- The groundwater budget stops the pump even inside a paid slot.
- A dry well stops the pump.
- A full 24-slot day plan is accepted, an older version is ignored, and a payment survives a re-plan.
- A water slot nobody has paid for gives its sun to the mill; when the farmer enters the code the pump takes over.
- The mill stops at its energy for the day, also with the link down, and for the rest of its slot when the sun is too weak to grind.
- After a power cut the caps and the day's energy are read from flash, all contactors are open, and the mill gets only the rest.
- A contactor that sticks or does not close stops everything with all coils off; nothing starts until someone resets it.
- A pump that does not start, or stops by itself, is started again every 30 seconds.
- A stop command stops the machine and keeps it off until reset_fault: for the next farmer, in the middle of a changeover and after a power cut.
- A fault whose number is not in our list stops the pump and is cleared by a reset like any other.
- The battery charger goes on after 5 minutes of spare sun and stays on or off for 10 minutes, unless the drive falls below 45 Hz for a minute.
- With a clock chip the board knows the time after a power cut and runs the plan without a network.
- A 9-digit code typed on the keypad without a booking opens the one it was made for, once; 0 and # is the reset at the machine, refused while the red button is in.
- Without a network one reading a minute waits in flash, through power cuts, for more than five days; the oldest goes first.
- A pump wired straight to the drive is run without a changeover, and mill hours are ignored.
- Bad JSON, missing fields, wrong types, unknown commands and oversized plans are ignored: the pump keeps running and the board does not restart.

</details>

## What it does not do
- The planner does not pump more water. A metered pump with the same machines and a simple queue pumps 1.7% more. What planning changes is who can rely on it: 81% of fields finished in time against 76%, more in 28 of 28 village-years, and 3% left half watered against 9%.
- An owner who only wants money should sell by the hour and add the mill: that brings about ₹73,000 a year, ours ₹56,000. The difference stays with the farmers, who pay less, and 81% of fields are finished instead of 65%. So the first customers are pumps that belong to a group, and owners whose pump waters only their own land today.
- We ask for the money before the water, or after the harvest for a small fee. Most sellers in the field paper take about 30% at the watering and the rest later. If our rule sends every fourth buyer away, the owner keeps about ₹51,000.
- Few owners run a second machine from a solar pump: 1 of 51 in a survey of 2023. Ours is a side income only if grain and fodder really come to the pump.
- Peak weeks stay short: 17% of requests get no solar water and go to a diesel pump (22% when water is sold by the hour).
- The solar forecast is worth little over planning on yesterday's sun: it finishes no more fields and the mill grinds 8% more flour. Even a perfect forecast would add only 0.3 points of finished fields.
- Cheap farm power is the biggest risk. If half of the buyers get their own connection the owner keeps about ₹41,000 a year. We would start where there is no farm line yet.
- It has not run in a village. The farmers, the drive and the phone line in the demo are simulated.

## What it costs, and who earns
| | |
|---|---|
| Kit for a pump that already stands there | about ₹1,84,000 with 18% GST, [part by part](docs/schneider/design-pack.md) |
| Flour mill and chaff cutter | about ₹83,000 with tax |
| Buried pipe to the fields, 300 m | about ₹1,20,000, where none is laid yet |
| Water | ₹4.00/m³ (₹120 for an hour in full sun); 33% cheaper than diesel per m³, 0% to 62% across diesel pumps of 15 to 30 m³/h and the two published prices |
| The owner keeps | about ₹56,000 a year in cash; about ₹50,000 when the owner sells by the hour; nothing when the pump waters only the owner's land |
| Without a mill or a cutter | about ₹32,000 a year from water alone |
| If a group hires an operator | 25% of sales is about ₹2,200 a month for some 156 hours, about ₹14 an hour |
| Our fee | ₹500 a month, flat, per pump |

| What is bought | Price | Cash a year | Paid back in |
|---|---|---|---|
| The kit, a mill and a cutter, where the pipe is already laid | ₹2,67,000 | ₹56,000 | 4.7 years |
| The same, and 300 m of buried pipe | ₹3,87,000 | ₹56,000 | 6.9 years |
| The kit and the pipe, water only | ₹3,04,000 | ₹32,000 | 9.6 years |
| The same as the second line, counting what the farmers save as well | ₹3,87,000 | ₹93,000 | 4.2 years |

These years count every buyer from the first day and no loan. Farmers save about ₹2,400 per hectare a year against hired diesel water. At ₹3.70/m³ an owner earns the same as by selling hours, if neither
has a mill.

## Water and carbon
Cheaper water can empty a well, so the cap comes first. 138 mm a year from the solar pump, inside the 234 mm the cap allows all pumps together in a safe block. The district already draws 68% of what may be drawn, so this water has to replace diesel water and not come on top.
Two of the district's 20 blocks are critical and four
semi-critical ([CGWB, 2025](https://www.jalshakti-dowr.gov.in/static/uploads/2025/11/711d8d476bbf498cd90f8038e7371227.pdf)); there the cap is cut and the planner refuses bookings above it. No field gets
more than its crop needs. CO₂ counts only the diesel that was not burned.

## Why the Altivar Solar drive
| The drive | What SinchaiSlot does with it |
|---|---|
| Finds the best working point of the panels by itself | The pump gives water from early morning, without a battery |
| Reports speed and power over Modbus | A second water meter: both give the flow through the pump curve, which checks the meter on the pipe and stands in for it |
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
