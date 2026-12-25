# SinchaiSlot

**A farmers' group in Samastipur, Bihar, had a solar pump. In a whole year it ran 72 hours. The pumps around it, the same size, ran 487 to 866.**

The sun was the same. What was missing was somebody who earns when a field is watered ([field paper](https://prod-qt-images.s3.amazonaws.com/indiawaterportal/import/sites/default/files/iwp2/catalysing_competitive_solar_irrigation_service_markets_rahul_banerjee_and_dheeraj_kumar_gupta_iwmi_akrsp.pdf), p. 7) and, we think, somebody who knows whose field comes next.
SinchaiSlot is ride-sharing for solar pumps. Neighbours book water with a missed call. They hear yes only if the sun can finish the field, and no while there is still time to hire
another pump. Every run leaves a receipt, and whoever runs the pump earns from every cubic metre. We begin with a small box beside the controller on the wall. Later a
Schneider Electric Altivar Solar drive can run the pump, a flour mill and a chaff cutter: water rides first, and the empty seats go to the mill.

| | |
|---|---|
| Live demo | https://sinchaislot.prashantthakur.dev |
| 90-second tour | https://sinchaislot.prashantthakur.dev/judge |
| Film | https://youtu.be/C9O-axQyVFM |
| Where we would start | Pusa block, Samastipur district, Bihar |
| Entry | Schneider Electric Yuva Yodha Energy Tech Hackathon 2026, Challenge 1: Sustainable Agriculture |

![One day at the pump, from the running app: the morning plan, a missed call, the new plan, the drive, the cloud, the receipt](docs/img/one-day.gif)

The day was not picked by hand. It is the dry day of 2024 and 2025 that lost the most water to a cloud the forecast had missed. So the flour mill got only 20 minutes on this day; in the
comparison below it grinds on 5 days of 10.

## The problem
- 72% of Bihar's farmers buy water from somebody else's pump ([survey of 2019](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)).
- Water from a hired diesel pump cost ₹120 an hour in Chakhaji, Samastipur, in 2016 to 2018 ([field paper](https://prod-qt-images.s3.amazonaws.com/indiawaterportal/import/sites/default/files/iwp2/catalysing_competitive_solar_irrigation_service_markets_rahul_banerjee_and_dheeraj_kumar_gupta_iwmi_akrsp.pdf)),
  and ₹170 across Bihar in 2021-22 ([1,440 farmers](https://ageconsearch.umn.edu/record/344383)). So two in three wheat growers water only once or twice.
- A missed watering costs more than the water: one more watering of wheat brings 0.45 t more a hectare, about ₹115 a kattha, for about ₹47 of our water ([survey of 7,649 growers](https://ageconsearch.umn.edu/record/315022)).
- Solar pumps stand still. The 5 HP solar pump of a farmers' group in Samastipur ran 72 hours in 2016-17, while the 5 pumps of the same size around it, each run by an owner who earns from it, ran 487 to 866; the year after, one farmer took the group's pump on contract and it ran 646. One village, one group, two years: an example and no proof. The small pumps of 2 to 3 kW that Bihar gave out one to a farmer run 250 to 400 hours a year ([India Forum](https://www.theindiaforum.in/public-policy/solar-pumps-are-key-bihars-rural-electrification-strategy)).
- Owners who sell water mostly sell it by the hour. The farmer pays the same under cloud, for less water: ₹4.83/m³ over the year (₹100 an hour). Nobody says beforehand
  whether the field will be finished.
- Where a neighbour has farm power, water is cheaper than ours: ₹63 to ₹76 an hour in the same survey. A farm connection is free, and the state wanted
  to reach every farmer by March 2026 ([its own page](https://betastate.bihar.gov.in/empowerlives)). So we go only where no farm line is in reach.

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
| The owner keeps, with a mill and a cutter as well<br><sub>for about ₹3,25,000 of equipment, a helper paid</sub> | – | ₹81,000 | **₹62,000** |

**What it is worth, where the pump stood still before.** The 103 families around one pump pay about ₹40,000 a year less than for hired diesel water, and whoever runs the pump keeps about ₹37,000 a year from water alone, or about ₹62,000 a year in cash with the mill and the cutter. A thousand such pumps would serve about 1 lakh families and every year leave 10 lakh litres of diesel unburned, which is 2,600 tonnes of CO₂.

The middle of 28 simulated years for each way of running the pump. The villages are built from the logs of seven
real pumps in Samastipur, and run on the real weather of 2024 and 2025. Diesel not burned: about 1,000 L a year per pump,
660 to 1,319 L for diesel pumps of 30 down to 15 m³/h, which is about 2.6 tonnes of CO₂ a year per pump. We count only fields that buy water. Over today's sellers the gain is small: 42 L a year more than a pump that already sells by the hour (0.1 t of CO₂); a pump that waters only its owner's land saves its neighbours nothing.

**Is it the planning, or only the mill?** We gave everybody the same mill and cutter, and we kept our own three rules in a notebook too:

| Same pump, same mill, same cutter | Sold by the hour | Sold per m³, whoever asks first | Our three rules, in a notebook | **SinchaiSlot** |
|---|---|---|---|---|
| Farmers' fields finished in time<br><sub>at least 95% of the water the field needed, from the sun</sub> | 82% | 87% | 93% | **92%** |
| Fields left half watered<br><sub>these farmers still have to hire a diesel pump</sub> | 7% | 5% | 1% | **1%** |
| Requests that get no solar water<br><sub>they were told no, or the sun was not enough</sub> | 11% | 7% | 6% | **6%** |
| What a farmer pays<br><sub>per m³ of solar water</sub> | ₹4.83 | ₹4.00 | ₹4.00 | **₹4.00** |
| A farming family saves<br><sub>a year, against hired diesel water</sub> | ₹210 | ₹380 | ₹370 | **₹370** |
| Diesel not burned<br><sub>litres a year per pump</sub> | 940 L | 1,020 L | 1,000 L | **990 L** |
| The owner keeps, running the pump<br><sub>cash a year after upkeep and a helper; with us also after our fee</sub> | ₹81,000 | ₹67,000 | ₹66,000 | **₹62,000** |
| A group keeps, with an operator paid a quarter of the sales<br><sub>the same upkeep, and our fee with us</sub> | ₹59,000 | ₹47,000 | ₹47,000 | **₹42,000** |

The helper, the operator and the upkeep cost the same in all columns. An hourly seller with a mill earns the most.

**The three rules make the difference, and not the software.** Finish the field that has started. Then water the one that dries out first. Say no at once when the sun is short.
The result: 92% of fields finished in time, against 87% with the same machines and a plain queue, more in 27 of 28 village-years; and 1% of fields left half watered, against 5% with the same machines and a plain queue. A notebook does this as well as we do and has no fee.
The yes or no by itself finishes no extra field, and it has a price: without the yes or no the same planner finishes 92% of fields, leaves 4% half watered and 4% without solar water; with it 92%, 1% and 6%. It is there because whoever hears no hears it
in time to hire another pump, and whoever hears yes can count on it: 99% of the fields it promised were finished in time.

**What the fee buys is the person who keeps the rules.** A year brings about 340 requests and 210 new plans because of the sky; for a person that would be some 130 hours, and our fee of ₹6,000 comes to ₹47 for each of them. 10 minutes a request and 20 a new plan are our guess. The pilot will count them. The phone answers at five in the morning, in four languages, tells each a time
(94% of fields get their water within an hour of the time told that morning; 3% do not get it that day), calls again when a cloud comes, counts the water and gives the mill what is left. If the server and the forecast are gone, the operator goes on from the list on the board. A group that has a
reliable person with a phone and a pencil does not need us, and we will give it [the board](docs/img/pump-board.png) and the rules.

**What a finished field is worth.** One watering bought from us saves a family little: about ₹370 a year for a family that buys water, 103 families to a pump, against about ₹210 when the water is sold by the hour. A watering that is missed costs far more: one more watering of wheat brings 0.45 t more a hectare, about ₹115 a kattha, for about ₹47 of our water. Our rules save few of those, though: the extra wheat is worth at most ₹4,000 a year around one pump against selling by the hour, and nothing against a plain queue.
And farmers who could now grow a winter and a summer crop with water from those seven pumps earned about ₹13,840 a year more ([field paper](https://prod-qt-images.s3.amazonaws.com/indiawaterportal/import/sites/default/files/iwp2/catalysing_competitive_solar_irrigation_service_markets_rahul_banerjee_and_dheeraj_kumar_gupta_iwmi_akrsp.pdf), p. 9). We do not count it, and the second crop also draws more water.

**It depends on the size.** Fields finished in time, for the seven real pumps and for one with as little land as the women in Muzaffarpur water today:

| Land within reach, families that buy | By the hour | Plain queue | **SinchaiSlot** | Kept a year with step one | With both steps |
|---|---|---|---|---|---|
| 3 ha, 17 | 98% | 100% | **96%** | −₹9,000 | ₹25,000 |
| 11.3 ha, 104 | 92% | 97% | **97%** | ₹27,000 | ₹54,000 |
| 13.2 ha, 100 | 84% | 90% | **94%** | ₹31,000 | ₹57,000 |
| 14.4 ha, 94 | 82% | 89% | **93%** | ₹37,000 | ₹60,000 |
| 16.6 ha, 120 | 83% | 88% | **92%** | ₹38,000 | ₹62,000 |
| 17 ha, 118 | 84% | 89% | **95%** | ₹37,000 | ₹62,000 |
| 22.5 ha, 106 | 75% | 81% | **87%** | ₹42,000 | ₹65,000 |
| 30.7 ha, 84 | 55% | 60% | **69%** | ₹56,000 | ₹75,000 |

A small group is served as well by a plain queue, and water alone does not pay for its upkeep. Our rules finish more fields than a plain queue from about 13 ha within reach of the pump. On a pump of 3 HP the same 17 farmers get 90% of their fields finished, 95% with a plain queue, and the owner loses about ₹7,000 a year, with the mill and the cutter: too small to share.
The minutes in which the pipe is carried cost everybody about the same: 20 minutes lost between two fields take us from 90% to 87%, a plain queue from 86% to 84% and the hourly seller from 80% to 77% (seven villages, one year).

**So this is who we would start with:** a 5 HP pump that belongs to a group and stands still for most of the year, with about 13 ha and 80 families in reach, no farm line nearby, and one person
who will run it for a share of the sales. Then owners whose pump waters only their own land. Not the seller next door: an owner who already sells by the hour gains about ₹2,500 a year from all of this, too little to pay for it.

**How many pumps is that?** Few, in Bihar, and we have not found ours yet. About 389 solar pumps of 5 to 6 HP are known in Bihar, and most of them sell water by the hour already: more than 200 with buried pipe and 189 run by women in Muzaffarpur. The 2,813 pumps of the state's own scheme have 2 to 3 kW, too small to share. India has more than 10 lakh solar pumps that were given out one to a farmer; how many of these have neighbours who would buy, nobody has counted. The first weeks of the [pilot](docs/pilot.md) are spent on the phone to find out.

**The 189 women in Muzaffarpur** who [each run a 5 HP solar pump of their own](https://yourstory.com/herstory/2026/09/meet-the-solar-didis-turning-sunlight-into-a-source-of-livelihood-in-rural-bihar) are not customers for our box. They water about 3 ha for 17 farmers each and
sell water well already. We would offer them the three rules and the board, and ask what we have not understood.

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
**We tested the simulation on real pumps first.** Seven sellers in one Samastipur village logged their hours in 2017-18.
We gave the simulation their land, their buyers and that year's sun and rain. One number was fitted, to the total only: the fields of these buyers need about
three times the water that the pumps sold, so 33% of the waterings are asked for here, and the rest are skipped or bought elsewhere.

| Pump | Hours sold, seller's log | Hours sold, simulated | Difference |
|---|---|---|---|
| 1 | 791 | 907 | +15% |
| 2 | 887 | 904 | +2% |
| 3 | 1,418 | 1,257 | -11% |
| 4 | 1,083 | 899 | -17% |
| 5 | 1,124 | 1,047 | -7% |
| 6 | 814 | 990 | +22% |
| 7 | 646 | 761 | +18% |

Correlation 0.88, average error 13%. A second figure was not used for the fit: a buyer needed 1.3 hours of water a kattha over a crop's life in the village; the simulation says 1.5. But the plain rule "so many hours for a hectare" does as well for the year's hours: average error 9%, correlation 0.91. So this
table shows that the simulation is not far off, and no more. The real test is the first season, and [what it should show](docs/pilot.md) is written down already.

**A good year and a poor one.** Finished in time: 91% in 2024 and 94% in 2025, against 80% and 83% by the hour. From 71% in the poorest tenth of village-years to 97% in the best.

**The app runs the rule we tested.** The yes or no on the phone, the water for each field, the cloud rule and the price come from the code of the comparison, and a test fails when they differ. Each of
the three pumps in the app has 18 hectares, like the real ones, and 50 households, about half as many.

**We compared with what people do today,** not with nothing: the owner's land only, and water sold by the hour. The prices are the village's own from 2016 to 2018, when its pumps were logged:
₹100 for an hour of solar water and ₹120 for an hour of diesel water, on the phone too. The kit is at the prices of 2026. Diesel water cost ₹170 five years later, which only makes the solar pump look better.

**The rules were chosen on other years.** The planner and the forecast were set on 2022 and 2023, and the comparison runs on 2024 and 2025. We ran it again after every change to
the model; the changes are in [the decision notes](docs/decisions). On 2024 and 2025 the solar forecast is off by 52 W/m² on average, 26% less than using yesterday's sun (70).

**We check it against the real sky, up to yesterday.** Three weather services say each evening what sun to expect; our model turns that into water.
On 206 of the 334 days from 1 January to 30 November 2026, none of them used for the fit, the sun gave at least our dim-day figure on 88%. The middle figure was off by
20 m³ a day; guessing "the same as yesterday" was off by 27 m³. The other 128 days, most of them from May to August, are left out because
the satellite record has gaps there, so this says little about the first weeks of the monsoon. The home page shows today and the last 30 days, misses included (`make sky`).

**We changed the assumptions.** What the owner keeps when one of them is wrong. If farmers can wait longer, our lead over a plain queue is 5 points if they wait 3 days, 4 points at 5 days, 3 points at 7 days.

| If this is different | Fields finished | Sun used | The owner keeps |
|---|---|---|---|
| **As published** | **92%** | **59%** | **₹62,000** |
| Farm power arrives: 75% of buyers gone | 100% | 44% | ₹33,000 |
| No machines: water only | same | less | ₹37,000 |
| Water price: ₹3.00 per m³ | same | same | ₹42,000 |
| Farm power arrives: 50% of buyers gone | 98% | 50% | ₹45,000 |
| Breakdowns: works 80% of days | 83% | 49% | ₹47,000 |
| Groundwater under stress: critical block, where we do not start | 76% | 51% | ₹51,000 |
| Water price: ₹3.50 per m³ | same | same | ₹52,000 |
| Grain: 15 kg a day at the mill | 92% | 53% | ₹53,000 |
| Farm power arrives: 25% of buyers gone | 95% | 55% | ₹54,000 |
| Mill price: ₹1.00 a kg | same | same | ₹55,000 |
| Breakdowns: works 90% of days | 88% | 55% | ₹56,000 |
| Moving the pipe: 20 minutes to carry the pipe to the next field | 91% | 57% | ₹58,000 |
| Moving the pipe: 10 minutes to carry the pipe to the next field | 91% | 58% | ₹60,000 |
| Groundwater under stress: semi-critical block, no more than last year | 90% | 58% | ₹60,000 |
| Worse forecast: forecast error 0.6 | 92% | 58% | ₹61,000 |
| Worse forecast: forecast error 0.2 | 92% | 59% | ₹61,000 |
| More patience: farmers can wait 5 days | 95% | 60% | ₹64,000 |
| More patience: farmers can wait 7 days | 97% | 61% | ₹65,000 |
| Mill price: ₹2.70 a kg | same | same | ₹66,000 |
| More demand: half of all waterings asked for at our pump | 83% | 65% | ₹73,000 |
| Grain: 85 kg a day at the mill | 92% | 68% | ₹74,000 |
| More demand: every watering asked for at our pump | 63% | 70% | ₹83,000 |
| Battery charging: 6 battery packs a day, charger and packs not counted | 92% | 84% | ₹84,000 |

**We tested the yes.** 0 of 303 sentences that were not a yes led to a booking, in four languages, on first contact with the sentences. Of 134 real yeses it understood 42 on first contact and asked the others again; 92 since we widened the rules on those same sentences. 37 of 64 questions in the farmers' own words got the right answer the first time the phone met them, 2 got the answer to another question and 0 led to a booking. On the set before it was 26 of 64; both sets have since been used to widen the rules. A question it does not know now goes to the operator. On a bad day, when the water was short or the crop is dead, it was right at the first try with 60 of 80 sentences by a writer who had seen no rule, and booked nothing by mistake. On 204 full test conversations, typed, it got 99.5% right with
0 wrong bookings. That is after fixes; the first run, on sentences we had never tuned for, got 88% of the conversations and
76% of the bookings right, also with none wrong (`reports/evals.json`). With 14% of the words misheard on purpose 84% went right, with 25% misheard 78%, and none led to a wrong booking. No real speech service has been tried on these voices.

**We ran the controller.** The real ESP32 firmware runs in an emulator against the simulated drive (`make firmware-evidence`):
- With the link down the paid slot still runs, and its receipt is sent on reconnect with the time the water ran.
- When the board loses power in mid-slot the drive stops itself; the plan and the metered volume are read from flash and the farmer gets the rest.
- Water, flour mill and chaff cutter share one drive in one day: 0 Hz, open, check, select, check, close, check, start. Never two contactors closed, and one total for each machine.
- Mill and cutter start only after somebody at the machine pressed the ready button and the horn sounded for 5 seconds; a press is good for one run and for 2 minutes.
- After the emergency stop is released nothing starts until somebody resets it, and a machine that stops by itself is held too.
- A board that no longer hears the drive sends one stop and is silent, so that the drive stops itself; it goes on only from a stopped drive.
- The water meter decides what is billed; when it is silent for 3 minutes the drive's estimate takes over, and a difference of more than 20% is reported.
- Plans, resets and the time are taken only with the right signature, for this pump and not an old one again; a stop needs none.

<details><summary>The other 35 of the 43 rules it passed</summary>

- With no clock the pump stays off.
- An unpaid slot does not run; a code works once; the pump stops at the booked volume.
- Slots of the same farmer that follow each other are one run and one receipt.
- Control: on the drive's factory setting the same power cut leaves an SLF1 fault.
- The groundwater limit stops the pump even inside a paid slot.
- A dry well stops the pump.
- A full 24-slot day plan is accepted, an older version is ignored, and a payment survives a re-plan.
- A contactor opens only when the motor stands and the drive sends no current, so not during the braking current that the drive gives from the factory.
- A water slot nobody has paid for gives its sun to the mill; when the farmer enters the code the pump takes over.
- The mill stops at its energy for the day, also with the link down, and for the rest of its slot when the sun is too weak to grind.
- After a power cut the limits and the day's energy are read from flash, all contactors are open, and the mill gets only the rest.
- A contactor that sticks or does not close stops everything with all coils off; nothing starts until someone resets it.
- After a power cut nothing starts until somebody resets what had stopped it, also when the cause cannot be seen any more.
- On a drive that is not set up nothing starts, and the board names the setting that is wrong: from the factory settings one after the other, for each motor, until all are right.
- When the panels give too little for the drive itself (USF, every evening) the pump goes on by itself when the sun is back; a mill waits for a person.
- A pump that turns below 30 Hz for 3 minutes, which its motor's bearing does not stand, rests for 10 minutes and is tried again; the booking keeps its right to all of its water.
- A run that a power cut ends gets its own receipt, up to the minute it was last seen running, so the next run of the booking carries only its own water.
- A pump that does not start, or stops by itself, is started again every 30 seconds.
- A stop command stops the machine and keeps it off until reset_fault: for the next farmer, in the middle of a changeover and after a power cut.
- Mill and cutter do not start until the drive has once reported an emergency stop, because a factory bridge that is still in makes every red button dead; the pump does.
- A fault whose number is not in our list stops the pump and is cleared by a reset like any other.
- The battery charger goes on after 5 minutes of spare sun and stays on or off for 10 minutes, unless the drive falls below 45 Hz for a minute.
- With a clock chip the board knows the time after a power cut and runs the plan without a network.
- A 9-digit code typed on the keypad without a booking opens the one it was made for, once; 0 and # is the reset at the machine, refused while the red button is in.
- Without a network one reading a minute waits in flash, through power cuts, for more than five days; the oldest goes first.
- A pump wired straight to the drive is run without a changeover, and mill hours are ignored.
- On a pump that keeps another maker's controller a relay runs it and an energy meter watches it: the paid volume comes by the water meter, also after a power cut, and mill hours are ignored.
- Without the speed of the pump power does not prove that water comes: after 3 minutes of power and no pulse from the water meter the pump stops, and nothing is billed for them.
- In 1.3 kW of sun a dry pump takes less than a pump needs to lift water, so power alone proves nothing: it rests after at most 5 minutes without water, and after the third time it stays off until somebody has looked.
- In 0.8 kW of sun a dry pump takes less than a pump needs to lift water, so power alone proves nothing: it rests after at most 5 minutes without water, and after the third time it stays off until somebody has looked.
- Beside another maker's controller the red button opens the wire of the relay, and the board sees it on an input of its own: the pump stays off after the button is let go, after a power cut and while the energy meter is silent, until somebody resets it.
- When the energy meter beside another maker's controller goes silent the relay drops, and the pump goes on when it answers again.
- A controller that was told to run and takes no power for 10 minutes is reported once; the pump goes on by itself when the sun is there.
- A relay that sticks beside another maker's controller is reported when the pump still takes power a minute after the stop; the red button stops it all the same.
- Bad JSON, missing fields, wrong types, unknown commands and oversized plans are ignored: the pump keeps running and the board does not restart.

</details>

## What it does not do
- It has not run in a village. The farmers, the drive and the phone line in the demo are simulated.
- The rules do the work, not the software. Kept in a notebook, with last week's water in place of a forecast, they finish 93% of fields, ours 92%, and the owner keeps ₹66,000 instead of ₹62,000, because there is no fee. What the fee buys is somebody who answers, writes and calls. Whoever has such a person should take the notebook.
- Step one lives on its buyers. With every buyer from the first day it is paid back in 1.6 years; with half of them in 3.8 years, and if an operator takes a quarter of the sales as well, in 17.0 years. Against the notebook it is never paid back.
- Cheap farm power is the biggest risk. The state counts 7.76 lakh farm connections at ₹0.55 a unit, and 1,408 of 1,555 planned farm lines are built (its own page, without a date). If half of the buyers get their own connection the owner keeps about ₹45,000 a year. We would start only where no farm line is in reach.
- A small group needs no planner. With 3 ha and 17 families a plain queue finishes 100% of fields and we 96%, and water alone does not cover the upkeep. Our rules finish more fields from about 13 ha on.
- The mill does not pay for the big kit by itself. Step two brings about ₹24,000 a year more for ₹2,88,000: 12 years, or 8 where 85 kg of grain come a day and not 40. And few owners run a second machine from a solar pump: 1 of 51 in a survey of 2023.

<details><summary>8 more things we found out against ourselves</summary>

- The biggest fields lose. Of the biggest quarter 17% get no solar water, against 7% in a queue, because a big field seldom fits between the others in three days. Of the smallest quarter 99% are finished, against 91%.
- Saying no costs something. 6% of requests get no solar water, in the busiest weeks; without the yes or no it would be 4%. In return 1% are left half watered and not 4%, and whoever hears a no hears it in time to hire another pump.
- Pumps compete. In the village of the field paper seven solar pumps sell water and most buyers changed the seller from one year to the next. Our simulation gives every pump its own buyers and sends whoever we refuse to a diesel pump.
- We ask for the money before the water, or after the harvest for a small fee. Most sellers in the field paper take about 30% at the watering and the rest later, and one who insists on it at once was among those who lost most buyers. If our rule sends every fourth buyer away, the owner keeps about ₹54,000.
- At noon our water is not cheaper. An hour in full sun costs ₹120 with us and ₹100 from a seller by the hour; under cloud ours costs less, and over the year 17% less. Whoever can choose will buy the noon hours there.
- An owner who only wants money should sell by the hour and add the mill: that brings about ₹81,000 a year, a price per m³ and a plain queue ₹67,000, ours ₹62,000, after a fee of ₹6,000. The rest of the difference to the hourly seller stays with the farmers, who pay less, and 92% of fields are finished instead of 82%.
- We let an hourly seller stop when the sun gives less than 40% of the full flow. One who sells at any flow finishes 84% of fields instead of 80%, and keeps ₹68,000 a year without any machine. In the same seven villages and one year ours finishes 90% and leaves the owner ₹58,000. The farmer pays such a seller the full hour for a trickle.
- The solar forecast is worth little over planning on yesterday's sun: it finishes no more fields and the mill grinds 7% more flour. Even a perfect forecast would finish no more either.

</details>

## What it costs, and who earns
Nobody has to begin with the big kit.

| | What | Price | What it brings |
|---|---|---|---|
| Before any kit | A mechanical water meter that needs no power, a phone, a notebook and [the board](docs/img/pump-board.png) | about ₹16,000, [meter, fittings, plumber](docs/schneider/first_kit.yaml) | The three rules, kept by hand |
| **Step one** | Our controller beside the one on the wall: it says when that one may run, counts the water and stops a dry pump. No new drive | about ₹59,000 with 18% GST, [drawing, risks, test sheet and parts](docs/schneider/step-one.md) | Bookings by phone, a receipt for every run, a plan that follows the sky |
| **Step two** | The Altivar Solar drive in place of the old controller, with a flour mill and a chaff cutter | about ₹2,88,000 more, [part by part](docs/schneider/design-pack.md) | The spare sun earns; one drive looks after three motors |

**What a group can do with its pump.** An operator gets a quarter of the sales in every row but the first. The pipe is laid, and there is no mill.

| | It buys | Price of water | Fields finished | The group keeps a year | The families save |
|---|---|---|---|---|---|
| Hand the pump out on contract | nothing | by the hour | not counted | ₹50,000, as agreed in 2017-18 | not counted |
| Sell by the hour | nothing | ₹4.83/m³ on average | 82% | ₹36,000 | ₹22,000 |
| Our three rules, in a notebook | ₹16,000 | ₹4.83/m³ | 93% | ₹36,000 | ₹23,000 |
| **Step one: the rules, the phone and our box** | **₹59,000** | **₹4.83/m³** | **92%** | **₹30,000** | **₹23,000** |
| Our three rules, in a notebook | ₹16,000 | ₹4.00/m³ | 93% | ₹24,000 | ₹40,000 |
| **Step one: the rules, the phone and our box** | **₹59,000** | **₹4.00/m³** | **92%** | **₹18,000** | **₹40,000** |

So money is no reason to buy our box. At the price the hourly seller gets, the three rules in a notebook take nothing from the group once the water meter is paid, and 93% of fields are finished instead of 82%. The box
costs a group about its fee, and does the asking, writing and calling. The lower price moves money from the group to the farmers, and the group decides on it. A contract is not
safe money either. The farmer who took the group's pump on contract sold 646 hours. At ₹100 an hour and the paper's running costs that left about ₹42,000, less than the ₹50,000 agreed; it takes some 750 hours to earn that.

| What is bought | Price | Cash a year | Paid back in | Left a year while a loan for it is paid back |
|---|---|---|---|---|
| Before any kit: a water meter, a phone and a notebook, pipe laid | ₹16,000 | ₹44,000 | 5 months | ₹40,000 |
| Step one where the pipe is laid, water only | ₹59,000 | ₹37,000 | 1.6 years | ₹25,000 |
| The same, for a group that pays an operator a quarter of the sales | ₹59,000 | ₹18,000 | 3.4 years | ₹5,000 |
| Step one and 300 m of buried pipe | ₹1,79,000 | ₹37,000 | 4.8 years | ₹1,000 |
| Step one for a small group, 3 ha and 17 farmers, pipe laid | ₹59,000 | −₹9,000 | never | −₹22,000 |
| Both steps at once: full kit, mill and cutter, pipe laid | ₹3,25,000 | ₹62,000 | 5.3 years | −₹5,000 |
| The same, and 300 m of buried pipe | ₹4,45,000 | ₹62,000 | 7.2 years | −₹30,000 |
| The same with the pipe, for a group that pays an operator | ₹4,45,000 | ₹42,000 | 10.7 years | −₹50,000 |
| The same group, counting also what its farmers save on water | ₹4,45,000 | ₹81,000 | 5.5 years | −₹10,000 |
| Step two alone: what it costs and brings on top of step one | ₹2,88,000 | ₹24,000 | 11.9 years | −₹35,000 |
| Both steps for a small group, 3 ha and 17 farmers, pipe laid | ₹3,25,000 | ₹25,000 | 13.1 years | −₹42,000 |

Every buyer comes from the first day in this table, and that will not happen. So this is step one again while the buyers are still coming:

| Step one, when so many buyers come | The owner keeps a year | Paid back in | With an operator, a quarter of the sales | Paid back in |
|---|---|---|---|---|
| Every buyer | ₹37,000 | 1.6 years | ₹18,000 | 3.4 years |
| 70% of the buyers | ₹27,000 | 2.2 years | ₹11,000 | 5.3 years |
| Half of the buyers | ₹16,000 | 3.8 years | ₹3,000 | 17.0 years |

Of the kit, about ₹77,000 of listed Schneider Electric parts in the full kit, and ₹1,200 in step one.
The loan is our assumption: 10% over 7 years, no subsidy. Buried pipe is about ₹1,20,000 at the price of 2016, where none is laid yet. All these years are counted against a pump that earns nothing today.
**Against the notebook step one is never paid back:** it costs more and earns no more. It is for a group that has nobody to keep the notebook. **Step two does not pay for itself through the mill alone.** It is for a pump whose
controller has to be replaced, for a village where much grain comes, and for pumps not bought yet.

| | |
|---|---|
| Water | ₹4.00/m³ (₹120 for an hour in full sun); 33% cheaper than diesel per m³, 0% to 65% across diesel pumps of 15 to 30 m³/h and the two published prices |
| The owner keeps | about ₹37,000 a year from water alone; about ₹62,000 a year in cash with both steps; about ₹59,000 when the owner sells by the hour; nothing when the pump waters only the owner's land |
| If a group hires an operator | 25% of sales is about ₹2,300 a month for some 159 hours, about ₹15 an hour |
| Our fee | ₹500 a month, flat, per pump; calls, SIM and server cost us about ₹300 of it |

Farmers save about ₹2,400 per hectare a year against hired diesel water. At ₹5.15/m³ an owner earns from water alone, after our fee, what selling hours brings. With our mill and cutter, against a seller who has none, it is ₹3.90.

**A pump that still has its supplier's care.** Suppliers of subsidised pumps must maintain them for five years ([ministry rules, 5.4](https://cdnbbsr.s3waas.gov.in/s3716e1b8c6cd17b771da77391355749f3/uploads/2024/01/20240118413909461.pdf)). We start with
older pumps, or with the supplier's and the agency's written consent. In step one the old controller stays in use; in step two it stays on the wall and can be connected again in an hour.
**A pump not bought yet** should be ordered with a controller that runs several machines, which adds about ₹17,960 to a 5 HP set; the same rules ask states to offer it, for a chaff
cutter or a flour mill. Our kit is for the pumps that stand there already, and it adds the water meter, the third motor and the booking.

## Water and carbon
Cheaper water can empty a well, so there is a limit. 150 mm a year from the solar pump; the ground can give all pumps together 234 mm, and irrigation in the district already draws about 226 of them. So this water has to replace diesel water and not come on top.
The seven real pumps draw from the deep, confined aquifer, because the shallow one was too weak for three crops (field paper, p. 2 and 8). CGWB counts both together, so at the first pump the level in the well is measured every month.

The rule: in a safe block a pump may give its fields what the ground can give them, or what the same fields drew in the year before the pump joined, whichever is more. In a
semi-critical block it may give no more than that year. In a critical block we do not start. In a safe block the limit stops the pump on 0 days a year, in a semi-critical one on 9, in a critical one on 66.

**In a safe block this limit protects nothing yet**, because it leaves out what all the other wells draw. So we start with the stricter one: in the pilot we hold every pump to what its fields drew the year before, as if the block were semi-critical: that costs 2 points of finished fields and the owner about ₹1,100 a year. The district uses 68.3% of what the ground gives; from 70% on it counts as semi-critical. Since the report before, 2 of its 20 blocks went over that line and 2 came back. Two of the blocks are critical and four
semi-critical ([CGWB, 2025](https://www.jalshakti-dowr.gov.in/static/uploads/2025/11/711d8d476bbf498cd90f8038e7371227.pdf)). No field gets more water than its soil lacks.
4 blocks of the district have arsenic in the ground water ([public health department](https://betastate.bihar.gov.in/phed/waterquality)), so the water is tested before the first season and nobody drinks at the outlet until then.

**What one pump cannot do.** All the waterings these fields need come to about 450 mm a year, about 2 times what the ground can give, and other pumps draw most of it. A farmer we refuse can still hire a diesel pump. Bringing the total down takes other
crops and less waste, not a better pump.

CO₂ counts only the diesel that was not burned: about 2.6 tonnes of CO₂ a year per pump. It would be about 490 L and 1.3 tonnes of CO₂ if half of the water would not have been pumped at all, and some of it will be: in the field paper the summer area grew by 127% after the solar pumps came, so part of the water was new.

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
The first start builds everything, then the API takes about a minute to fill the demo. No key or account is needed. If a port is taken: `WEB_PORT=3100 API_PORT=8100 docker compose up`. Without Docker: `uv sync -p 3.12`, `make api`, and in `apps/web`: `pnpm install && pnpm dev`.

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
- **Assumed:** 59 values we found no source for, each marked with its reason in `packages/schemas/sinchai_schemas/constants.yaml`.
- **To check before a field trial:** Altivar registers without a published address (SPD, NPR, PVSA, LDCA, LITR, GPPT, GPTT, SLFV, PVLD, PVLT, PVCS, PCQ1-PCQ5, PCP1-PCP5, JAMS, DC_BUS_VOLTAGE, SOLAR_POWER, MPPT_STATE; never read), fault codes without a
  confirmed number (SCF2, TSF), whether the controllers on the walls in Bihar have an input for a remote stop, on which step one stands, a vendor quote for the kit, today's diesel and mill prices, and our Maithili and Bhojpuri
  sentences with a native speaker.
