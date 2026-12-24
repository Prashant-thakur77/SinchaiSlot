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

The day was not picked by hand. It is the dry day of 2024 and 2025 that lost the most water to a cloud the forecast had missed. So the flour mill waits on this day; in the
comparison below it grinds on 5 days of 10.

## The problem
- 72% of Bihar's farmers buy water from somebody else's pump ([survey of 2019](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)).
- Water from a hired diesel pump cost ₹120 an hour in Chakhaji, Samastipur, in 2016 to 2018 ([field paper](https://prod-qt-images.s3.amazonaws.com/indiawaterportal/import/sites/default/files/iwp2/catalysing_competitive_solar_irrigation_service_markets_rahul_banerjee_and_dheeraj_kumar_gupta_iwmi_akrsp.pdf)),
  and ₹170 across Bihar in 2021-22 ([1,440 farmers](https://ageconsearch.umn.edu/record/344383)). So two in three wheat growers water only once or twice.
- A missed watering costs more than the water: one more watering of wheat brings 0.45 t more a hectare, about ₹115 a kattha, for about ₹47 of our water ([survey of 7,649 growers](https://ageconsearch.umn.edu/record/315022)).
- Solar pumps given out one to a farmer, small ones of 2 to 3 kW, run 250 to 400 hours a year. Bigger ones of 5 to 6 HP, whose owners laid pipe
  and sell water to their neighbours, run 1,000 to 1,500 hours ([India Forum](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)).
- Those owners mostly sell by the hour. The farmer pays the same under cloud, for less water: ₹4.83/m³ over the year (₹100 an hour). Nobody says beforehand
  whether the field will be finished.

## What changes
| In one year, one 5 HP pump | Owner's own land only | Sold by the hour | **SinchaiSlot** |
|---|---|---|---|
| Hours the pump runs in a year<br><sub>water only</sub> | 250 | 1,030 | **1,260** |
| Sun put to work<br><sub>of what the panels can give in a year</sub> | 8% | 37% | **58%** |
| What a farmer pays<br><sub>per m³; hired diesel pump ₹6.00 where the solar pump is not shared</sub> | ₹6.00 | ₹4.83 | **₹4.00** |
| Farmers' fields finished in time<br><sub>at least 95% of the water the field needed, from the sun</sub> | 0% | 65% | **82%** |
| Diesel not burned<br><sub>litres per hectare a year, only on fields that buy water</sub> | 0 L | 55 L | **59 L** |
| Farmers save<br><sub>per hectare a year, against hired diesel water</sub> | ₹0 | ₹1,200 | **₹2,400** |
| The owner keeps<br><sub>cash a year after upkeep, helper and our fee; water on their own land not counted</sub> | ₹0 | ₹50,000 | **₹56,000** |

The middle of 28 simulated years for each way of running the pump. The villages are built from the logs of seven
real pumps in Samastipur, and run on the real weather of 2024 and 2025. Diesel not burned: about 900 L a year per pump,
606 to 1,211 L for diesel pumps of 30 down to 15 m³/h, which is about 2.4 tonnes of CO₂ a year per pump. We count only fields that buy water: 64 L a year more than a pump that already sells by the hour (0.2 t of CO₂); a pump that waters only its owner's land saves its neighbours nothing.

**Is it the planning, or only the mill?** We gave the other sellers the same mill and cutter:

| Same pump, same mill, same cutter | Sold by the hour | Sold per m³, whoever asks first | **SinchaiSlot** |
|---|---|---|---|
| Farmers' fields finished in time<br><sub>at least 95% of the water the field needed, from the sun</sub> | 65% | 76% | **82%** |
| Fields left half watered<br><sub>these farmers still have to hire a diesel pump</sub> | 10% | 9% | **2%** |
| What a farmer pays<br><sub>per m³ of solar water</sub> | ₹4.83 | ₹4.00 | **₹4.00** |
| A farming family saves<br><sub>a year, against hired diesel water</sub> | ₹190 | ₹360 | **₹350** |
| The owner keeps, running the pump<br><sub>cash a year after upkeep and a helper; with us also after our fee</sub> | ₹73,000 | ₹63,000 | **₹56,000** |
| A group keeps, with an operator paid a quarter of the sales<br><sub>the same upkeep, and our fee with us</sub> | ₹53,000 | ₹44,000 | **₹38,000** |

The helper, the operator and the upkeep cost the same in all three columns. An hourly seller with a mill earns the most; a plain queue also leaves the
owner more than we do, and most of that is our fee. What the fee buys is for the farmers: about ₹350 a year for a family that buys water, 102 families to a pump, against
about ₹190 when the water is sold by the hour, and a yes they can rely on.

**What makes the difference is three rules.** Finish the field that has started. Then water the one that dries out first. Say no at once when the sun is short.
The result: 82% of fields finished in time, against 76% with the same machines and a plain queue, more in 28 of 28 village-years; and 2% of fields left half watered, against 9% with the same machines and a plain queue.
The rules are simple enough for a notebook: 82% of fields finished when the same rules are kept on paper, with last week's water in place of a forecast. The yes or no by itself finishes no extra field: without the yes or no the same planner finishes 83% of fields and leaves 8% half watered, against 82% and 2% with it. It is there
because whoever hears no in the morning can hire a pump the same day, and whoever hears yes can count on it.

**What the software is for** is to keep the rules for a hundred families at once: it answers the missed call, knows what the crop needs, tells each a time (92% of fields get their water within an hour of the time told that morning; 4% do not get it that day), calls again when a cloud comes, counts the
water and gives the mill what is left. If the server and the forecast are gone, the operator can go on from the list on the board.

**So this is who we would start with:** a pump that belongs to a group and is run by one person who earns from every cubic metre. The one group-owned pump in the field paper ran 72 hours a year with an employee and 646 the year after, when one farmer took it on contract.
Then owners whose pump waters only their own land today. Not the seller who already sells by the hour: an owner who already sells by the hour gains about ₹6,000 a year from all of this, too little to pay for it.

## How a day works
1. **Missed call.** The farmer rings and hangs up; it costs nothing. Saathi calls back in Hindi, Maithili, Bhojpuri or English, works out the
   water the crop needs (FAO-56) and offers a time and a price for the field, in kattha.
2. **A promise that can be kept, or a clear no.** A field gets a yes only if the sun can finish it before the crop needs the water, inside the
   groundwater cap. Everyone else hears no at once, with the price of the nearest diesel pump, and gets a call when a place becomes free.
   98% of the fields it promised were finished in time.
3. **The drive runs, the water is counted.** The Altivar Solar drive starts the pump and a meter on the pipe counts the cubic metres. The
   drive's speed gives the same figure a second time, and stands in when the meter is silent. When a cloud comes the day is planned again, and every farmer whose time moves gets a call.
4. **Spare sun works.** The same drive switches to the flour mill, or to the chaff cutter when the sun is too weak for the mill, one motor at a time.
5. **A receipt for every run.** Water, energy, price and diesel saved, chained so that a changed receipt shows.

![The software plans, the controller at the pump decides: people, server, and the controller with the Altivar Solar drive](docs/architecture.png)

## Can you trust the numbers?
**We tested the simulation on real pumps first.** Seven sellers in one Samastipur village logged their hours in 2017-18.
We gave the simulation their land, their buyers and that year's sun and rain. One number was fitted, to the total only: the fields of these buyers need about
three times the water that the pumps sold, so 31% of the waterings are asked for here, and the rest are skipped or bought elsewhere.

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
table shows that the simulation is not far off, and no more. The real test is the first season, and [what it should show](docs/pilot.md) is written down already.

**A good year and a poor one.** Finished in time: 74% in 2024 and 86% in 2025, against 60% and 70% by the hour. From 62% in the poorest tenth of village-years to 90% in the best.

**The app runs the rule we tested.** The yes or no on the phone, the water for each field, the cloud rule and the price come from the code of the comparison. Each of
the three pumps in the app has 18 hectares, like the real ones, and 50 households, about half as many.

**We compared with what people do today,** not with nothing: the owner's land only, and water sold by the hour.

**The rules were chosen on other years.** The planner and the forecast were set on 2022 and 2023, and the comparison runs on 2024 and 2025. We ran it again after every change to
the model; the changes are in [the decision notes](docs/decisions). On 2024 and 2025 the solar forecast has 35% lower error than using yesterday's sun.

**We check it against the real sky, up to yesterday.** Three weather services say each evening what sun to expect; our model turns that into water.
On 206 days of 2026, none of them used for the fit, the sun gave at least our dim-day figure on 88%. The middle figure was off by
20 m³ a day; guessing "the same as yesterday" was off by 27 m³. The home page shows today and the last 30 days, misses included (`make sky`).

**We changed the assumptions.** What the owner keeps when one of them is wrong. If farmers can wait longer, our lead over a plain queue is 6 points if they wait 3 days, 4 points at 5 days, 4 points at 7 days.

| If this is different | Fields finished | Sun used | The owner keeps |
|---|---|---|---|
| **As published** | **82%** | **58%** | **₹56,000** |
| Smaller group: 3 ha and 17 farmers | 97% | 41% | ₹24,000 |
| No machines: water only | same | less | ₹32,000 |
| Farm power arrives: 75% of buyers gone | 96% | 45% | ₹32,000 |
| Water price: ₹3.00 per m³ | same | same | ₹38,000 |
| Farm power arrives: 50% of buyers gone | 90% | 50% | ₹41,000 |
| Groundwater under stress: critical block, where we do not start | 68% | 50% | ₹45,000 |
| Breakdowns: works 80% of days | 75% | 49% | ₹46,000 |
| Water price: ₹3.50 per m³ | same | same | ₹47,000 |
| Grain: 15 kg a day at the mill | 82% | 52% | ₹48,000 |
| Mill price: ₹1.00 a kg | same | same | ₹49,000 |
| Breakdowns: works 90% of days | 78% | 53% | ₹50,000 |
| Farm power arrives: 25% of buyers gone | 87% | 55% | ₹51,000 |
| Worse forecast: forecast error 0.6 | 81% | 56% | ₹55,000 |
| Groundwater under stress: semi-critical block, no more than last year | 81% | 57% | ₹55,000 |
| Worse forecast: forecast error 0.2 | 82% | 58% | ₹56,000 |
| More patience: farmers can wait 5 days | 85% | 59% | ₹59,000 |
| More patience: farmers can wait 7 days | 87% | 60% | ₹61,000 |
| Mill price: ₹2.70 a kg | same | same | ₹61,000 |
| Grain: 85 kg a day at the mill | 82% | 67% | ₹69,000 |
| More demand: every watering asked for at our pump | 58% | 68% | ₹76,000 |
| Battery charging: 6 battery packs a day | 82% | 81% | ₹78,000 |

**We tested the yes.** 0 of 303 sentences that were not a yes led to a booking, in four languages, on first contact with the sentences. It understood 92 of 134 real yeses at once and asked the others again. 37 of 64 questions in the farmers' own words got the right answer the first time the phone met them, 2 got the answer to another question and 0 led to a booking. The others were asked again. We have widened the rules since, and a question it does not know now goes to the operator. On 204 full test conversations it got 99.5% right with
0 wrong bookings, after fixes from a first run that is kept in `reports/evals.json`.

**We ran the controller.** The real ESP32 firmware runs in an emulator against the simulated drive (`make firmware-evidence`):
- With the link down the paid slot still runs, and its receipt is sent on reconnect with the time the water ran.
- When the board loses power in mid-slot the drive stops itself; the plan and the metered volume are read from flash and the farmer gets the rest.
- Water, flour mill and chaff cutter share one drive in one day: 0 Hz, open, check, select, check, close, check, start. Never two contactors closed, and one total for each machine.
- Mill and cutter start only after somebody at the machine pressed the ready button and the horn sounded for 5 seconds; a press is good for one run and for 2 minutes.
- After the emergency stop is released nothing starts until somebody resets it, and a machine that stops by itself is held too.
- A board that no longer hears the drive sends one stop and is silent, so that the drive stops itself; it goes on only from a stopped drive.
- The water meter decides what is billed; when it is silent for 3 minutes the drive's estimate takes over, and a difference of more than 20% is reported.
- Plans, resets and the time are taken only with the right signature, for this pump and not an old one again; a stop needs none.

<details><summary>The other 24 of the 32 rules it passed</summary>

- With no clock the pump stays off.
- An unpaid slot does not run; a code works once; the pump stops at the booked volume.
- Slots of the same farmer that follow each other are one run and one receipt.
- Control: on the drive's factory setting the same power cut leaves an SLF1 fault.
- The groundwater limit stops the pump even inside a paid slot.
- A dry well stops the pump.
- A full 24-slot day plan is accepted, an older version is ignored, and a payment survives a re-plan.
- A water slot nobody has paid for gives its sun to the mill; when the farmer enters the code the pump takes over.
- The mill stops at its energy for the day, also with the link down, and for the rest of its slot when the sun is too weak to grind.
- After a power cut the limits and the day's energy are read from flash, all contactors are open, and the mill gets only the rest.
- A contactor that sticks or does not close stops everything with all coils off; nothing starts until someone resets it.
- After a power cut nothing starts until somebody resets what had stopped it, also when the cause cannot be seen any more.
- On a drive that is not set up nothing starts, and the board names the setting that is wrong: from the factory settings one after the other, for each motor, until all are right.
- When the panels give too little for the drive itself (USF, every evening) the pump goes on by itself when the sun is back; a mill waits for a person.
- A run that a power cut ends gets its own receipt, up to the minute it was last seen running, so the next run of the booking carries only its own water.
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
- It has not run in a village. The farmers, the drive and the phone line in the demo are simulated.
- Cheap farm power is the biggest risk. If half of the buyers get their own connection the owner keeps about ₹41,000 a year. We would start where there is no farm line yet.
- The biggest fields lose. Of the biggest quarter 30% get no solar water, against 16% in a queue, because a big field seldom fits between the others in three days. Of the smallest quarter 93% are finished, against 79%.
- Peak weeks stay short: 17% of requests get no solar water and go to a diesel pump (22% when water is sold by the hour).
- Few owners run a second machine from a solar pump: 1 of 51 in a survey of 2023. Ours is a side income only if grain and fodder really come to the pump.
- We ask for the money before the water, or after the harvest for a small fee. Most sellers in the field paper take about 30% at the watering and the rest later. If our rule sends every fourth buyer away, the owner keeps about ₹51,000.
- An owner who only wants money should sell by the hour and add the mill: that brings about ₹73,000 a year, ours ₹56,000. The difference stays with the farmers, who pay less, and 82% of fields are finished instead of 65%.
- An owner with the same mill, a price per m³ and a plain queue keeps about ₹6,500 a year more than with us; ₹6,000 of that is our fee.
- We let an hourly seller stop when the sun gives less than 40% of the full flow. One who sells at any flow finishes 5 points more fields, and our lead over them is smaller by that much.
- The solar forecast is worth little over planning on yesterday's sun: it finishes no more fields and the mill grinds 8% more flour. Even a perfect forecast would finish no more either.
- The rules do the work, not the optimiser. Kept in a notebook, with last week's water in place of a forecast, they finish 82% of fields too. The software keeps them for a hundred families by phone, counts the water and gives the mill the sun that is left. Saying yes or no finishes no extra field either: it leaves 2% half watered instead of 8%, and whoever hears a no can hire a pump the same day.

## What it costs, and who earns
| | |
|---|---|
| Kit for a pump that already stands there | about ₹2,16,000 with 18% GST, [part by part](docs/schneider/design-pack.md) |
| Flour mill and chaff cutter | about ₹83,000 with tax |
| Buried pipe to the fields, 300 m | about ₹1,20,000, where none is laid yet |
| Water | ₹4.00/m³ (₹120 for an hour in full sun); 33% cheaper than diesel per m³, 0% to 65% across diesel pumps of 15 to 30 m³/h and the two published prices |
| The owner keeps | about ₹56,000 a year in cash; about ₹50,000 when the owner sells by the hour; nothing when the pump waters only the owner's land |
| Without a mill or a cutter | about ₹32,000 a year from water alone |
| If a group hires an operator | 25% of sales is about ₹2,200 a month for some 156 hours, about ₹14 an hour |
| Our fee | ₹500 a month, flat, per pump; calls, SIM and server cost us about ₹300 of it |

| What is bought | Price | Cash a year | Paid back in |
|---|---|---|---|
| The kit, a mill and a cutter, where the pipe is already laid | ₹2,99,000 | ₹56,000 | 5.3 years |
| The same, and 300 m of buried pipe | ₹4,19,000 | ₹56,000 | 7.4 years |
| The first line, for a group that pays an operator a quarter of the sales | ₹2,99,000 | ₹38,000 | 7.9 years |
| The same group, with the pipe | ₹4,19,000 | ₹38,000 | 11.1 years |
| The same group with the pipe, counting also what its farmers save on water | ₹4,19,000 | ₹74,000 | 5.6 years |
| The kit and the pipe, water only | ₹3,36,000 | ₹32,000 | 10.6 years |
| The kit, a mill and a cutter for a small group, 3 ha and 17 farmers, pipe laid | ₹2,99,000 | ₹24,000 | 12.3 years |

These years count every buyer from the first day and no loan. Farmers save about ₹2,400 per hectare a year against hired diesel water. At ₹3.70/m³ an owner earns the same as by selling hours, if neither
has a mill.

**A pump that still has its supplier's care.** Suppliers of subsidised pumps must maintain them for five years ([ministry rules, 5.4](https://cdnbbsr.s3waas.gov.in/s3716e1b8c6cd17b771da77391355749f3/uploads/2024/01/20240118413909461.pdf)). We start with
older pumps, or with the supplier's and the agency's written consent; the old controller stays on the wall and can be connected again in an hour.
**A pump not bought yet** should be ordered with a controller that runs several machines, which adds about ₹17,960 to a 5 HP set; the same rules ask states to offer it, for a chaff
cutter or a flour mill. Our kit is for the pumps that stand there already, and it adds the water meter, the third motor and the booking.

## Water and carbon
Cheaper water can empty a well, so there is a cap. 138 mm a year from the solar pump; the ground can give all pumps together 234 mm. The district already draws 68% of what may be drawn, so this water has to replace diesel water and not come on top.
The rule: in a safe block a pump may give its fields what the ground can give them, or what the same fields drew the year before, whichever is more. In a
semi-critical block it may give no more than last year. In a critical block we do not start. Two of the district's 20 blocks are critical and four
semi-critical ([CGWB, 2025](https://www.jalshakti-dowr.gov.in/static/uploads/2025/11/711d8d476bbf498cd90f8038e7371227.pdf)). The planner refuses bookings above the cap, and no field gets more than its crop needs.

**What one pump cannot do.** All the waterings these fields need come to about 530 mm a year, about 2 times what the ground can give, and other pumps draw most of it. A farmer we refuse can still hire a diesel pump. Bringing the total down takes other
crops and less waste, not a better pump.

CO₂ counts only the diesel that was not burned: about 2.4 tonnes of CO₂ a year per pump. It would be about 450 L and 1.2 tonnes of CO₂ if half of the water would not have been pumped at all, and some of it will be: in the field paper the summer area grew by 127% after the solar pumps came, so part of the water was new.

## Why the Altivar Solar drive
| The drive | What SinchaiSlot does with it |
|---|---|
| Finds the best working point of the panels by itself | The pump gives water from early morning, without a battery |
| Reports speed and power over Modbus | A second water meter: both give the flow through the pump curve, which checks the meter on the pipe and stands in for it |
| Holds settings for several motors | One drive for the pump, the mill and the cutter, changed over at standstill through interlocked contactors |
| Reports fault codes | The operator app says what to check, from the drive's manual |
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
- **Assumed:** 52 values we found no source for, each marked with its reason in `packages/schemas/sinchai_schemas/constants.yaml`.
- **To check before a field trial:** Altivar registers without a published address (SPD, NPR, PVSA, LDCA, LITR, GPPT, GPTT, SLFV, PVLD, PVLT, PVCS, PCQ1-PCQ5, PCP1-PCP5, JAMS, DC_BUS_VOLTAGE, SOLAR_POWER, MPPT_STATE; never read), fault codes without a
  confirmed number (SCF2, TSF), a vendor quote for the kit, today's diesel and mill prices, and our Maithili and Bhojpuri
  sentences with a native speaker.
