# 0011 The yearly comparison runs on seven real pumps, and a promise is part of the plan

The first yearly comparison ran on an invented village of 50 households. It said the pump used almost all of its sun.
A field paper from Samastipur (constants.yaml, `field_paper`) prints the sellers' logs of seven shared 5 HP solar pumps
in one village for April 2017 to March 2018: land, buyers and hours for each pump. The comparison now starts from those.

| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| Each simulated village is one of the seven logged pumps | Anyone who asks "how do you know?" | Land, buyers and hours come from a log, not from us | One village, one year, eight years ago | Built in `sinchai_sim/field.py`, checked by `python -m sinchai_sim.field` |
| One fitted number: the share of a field's irrigations bought at this pump | The same reader | Six of seven pumps could be wrong and we would see it; only the total is fitted | It hides why people buy elsewhere | Built. Fitted on 2017-18, used unchanged on 2024 and 2025 |
| A field is promised only if the coming sun can finish it | A farmer who would otherwise pay for half an irrigation and hire diesel for the rest | Fewer half-watered fields than a plain queue with the same machines | Some farmers hear "not this time" at once | Built in `sinchai_planner/promise.py`. Whoever is left out goes first next time |
| The promise counts on 80% of the expected water | The same farmer, on a cloudy day | On 2022-23, 98% of promises are kept instead of 97% when all of the forecast is counted on, with as many fields finished | A little sun is left for the mill | 0.8, chosen on 2022-23, before 2024-25 was opened (`reports/tuning.json`) |
| A field that has started is finished before the next one begins | The farmer in the field when a cloud passes | On 2022-23 half-watered fields fall from 4% to 2% and finished ones rise from 81% to 83% | The plan is sometimes left by an hour | Built in the simulation; in the live planner a started field has the highest weight |
| Hourly selling is billed by the minute the pump runs, in the baseline too | Fairness to the baseline | The seller's log and our baseline earn the same per hour | None | Built |
| Water costs ₹3.50 a m³, not ₹3.00 | The owner, who must not earn less than by selling hours | About a quarter less than hourly water for the farmer, and below diesel in every case we tried | Dearer than our first price; an owner who already sells hours keeps about ₹3,000 a year less, and is level at ₹3.70 | Built (`sinchaislot_tariff_rs_per_m3`) |
| A diesel pump gives 20 m³ an hour, not 30 | Anyone checking the diesel saving | Fits the field paper: the solar pump waters 1.5 to 2 times more land in an hour | Our estimate | 20, and every saving is also given as a range for 15 to 30 |
| Upkeep of ₹10,000 a year and ₹20 an hour, a helper for the machines, a flat fee of ₹500 a month | The owner | What is left is cash, not turnover | Our fee and the helper's share are assumptions | Built in `metrics.owner_cash` |
| The kit is priced part by part | The buyer, and Schneider | A price one can argue with line by line | No vendor quote yet | `docs/schneider/bom.yaml`, 18% GST included |
| Battery charging earns nothing | Anyone who knows that Bihar homes get 125 free units a month | One doubtful income less | The charger stays in the demo | No income counted; six packs a day is a case in the sweep |
| Groundwater cap of 234 mm a year, not 450 | A block officer | Worked out from CGWB's figures for the district, the stricter of two readings | A district figure, not a village one | Built. In a safe block it does not bind; in stressed blocks it is cut further and does. Changed in 0016 |

## The check against the logs
Selling by the hour was simulated on the real sun and rain of 2017-18 and compared with the logs
(`reports/field_check.json`). Hours sold by the seven pumps: correlation 0.90, average error 14%, worst pump 24%. A
seller's yearly income comes out at ₹96,729 against ₹96,617 in the paper; it was not fitted.

What the check does not show: that people would buy the same way under our rules, or that 2017 is like today. Cheap farm
connections have spread since. "Buyers lost to the grid" in the sweep asks what is left when a quarter, half or three
quarters of the buyers go.

## What we stopped saying
- "94% of the sun is used." That needed invented demand for the mill and the batteries.
- "The groundwater cap is held in every run, against none." True, but a safe block never reaches it.
- "The planner saves diesel." The machines use the spare sun; the planner decides who can rely on the water.
- Payback of a ₹6 lakh unit. Our kit goes on a pump that already stands there.
