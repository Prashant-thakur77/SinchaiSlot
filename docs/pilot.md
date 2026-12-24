# The first pump, and the ten after it

For the pump owner, the partner on site and the engineer who sign up for this. Nothing here has happened yet. The numbers we expect are written
down now, before anybody goes there, so that the season can prove us wrong.

## What one season has to answer
1. Does the kit run a real pump, a mill and a cutter from the same panels, safely, from March to May?
2. Do farmers book by missed call, pay before the water comes, and come back?
3. Does the simulation describe a real village? If not, the numbers in our README are withdrawn and worked out again.

## Is this the right place?
Every line has to be a yes before the kit is ordered.

| Question | Why it matters | How we find out |
|---|---|---|
| Does a 5 HP three-phase solar pump stand there and work? | The kit goes on an existing pump | We run it for an hour at noon and measure flow and current |
| Is there no cheap farm power line within reach of the fields? | Where there is one, electric water is cheaper than ours | A walk with the owner, and the date on which the power company plans a line |
| Do at least 91 households farm within reach of the pipe? | The smallest of the seven real pumps had that many buyers; below it our numbers say nothing | A list with each field's size and crop |
| Does the owner want to sell water at a fixed price per m³? | The owner's own field always comes first; the rest is shared | A talk, then one page in Hindi with a signature |
| Is a flour mill or a chaff cutter within 40 m, or wanted there? | It uses the sun that no field needs | A look, and what people pay for grinding today |
| Is the block not over-used, and the well not falling? | We do not want to sell the last water | The CGWB block list, and the water level measured before and after |
| Does one mobile network reach the pump? | Bookings come over it; the paid plan runs without it | A phone at the pump, morning and evening |
| Is there a person who will be the operator? | Somebody opens the valve, takes cash and hears complaints | The owner names one; two days of training |

## Who does what
| Who | Does |
|---|---|
| Owner | Lends the pump, keeps the income, may end it on any day |
| Operator (Saur Mitra) | Opens the valves, takes cash, presses stop, calls us |
| Electrician with a licence | Fits the kit from the [design pack](schneider/design-pack.md), tests earth and emergency stop, signs |
| Engineer from Schneider Electric | Reviews the design before anything is ordered and looks at the photos of the finished cabinet |
| Partner on site | Introduces us, sits in the first village meeting, hears complaints about us |
| We | Run the phone line and the plan, answer when something breaks, publish the numbers |

## Steps
| When | What | Done when |
|---|---|---|
| 8 weeks before | Site list above, meeting in the village, owner's page signed | Every line is a yes |
| 6 weeks before | Design review, supplier quotes, kit ordered | Quotes replace the allowances in the parts list |
| 3 weeks before | Kit fitted next to the old controller. The old one stays on the wall and can be connected again in an hour. The [board](https://sinchaislot.prashantthakur.dev/board) with the price, the steps and the rules in Hindi goes up | Electrician's sheet signed; each contactor has been made to fail once |
| 2 weeks before | Drive and water meter read side by side for ten hours, at five different speeds | The drive's figure for the flow is within 10% of the meter |
| 1 week before | Ten bookings without money. People speak to the phone line in their own words | The farmer gets what the call promised; wrong words corrected by a speaker of Maithili |
| Season | 1 March to 31 May: paid water. A visit in the first week and then once a month | |
| 2 weeks after | Numbers against the table below, in the village first and then in public | The table has a third column |

<img src="img/pump-board.png" width="420" alt="The board for the pump house in Hindi: the number for missed calls, the price of 3.50 rupees for a cubic metre, four steps, five rules and what to do in danger">

## What we expect to measure
From the same simulated village-years as in the README (28 of them, built on seven real pumps). Eight in ten fall inside these
limits. They are wide because the seven pumps differ. Once the land and the households of the real place are counted we run it again
for that place, and publish the narrower limits before the first paid litre.

| 1 March to 31 May | We expect | Measured with |
|---|---|---|
| Hours the pump runs | 500 to 630 | The controller's log, and once a month the drive's own hour counter |
| of these in March | 170 to 230 | The same log |
| of these in April | 220 to 290 | The same log |
| of these in May | 40 to 140 | The same log |
| Water pumped, m³ | 10,110 to 12,450 | The water meter on the outlet pipe |
| Waterings asked for | 90 to 170 | Missed calls and bookings, also those we had to refuse |
| Of these, finished in time from the sun | 63% to 94% | Receipts, and a call to ten farmers a week: did you also hire diesel? |
| Promises kept | 95% to 100% | Each promise against its receipt |
| Flour ground, kg | 1,410 to 2,090 | The mill's own weighing book |
| Hours of the chaff cutter | 42 to 74 | The drive, in the cutter's configuration |
| Farmers pay for water | ₹28,000 to ₹35,000 | The cash book and the payment app |

## What would prove us wrong
| If we see | Then the mistake is | And we |
|---|---|---|
| Fewer promises kept than 95% | In the forecast or in the pump curve | Promise less from the next morning on: count on a smaller part of the expected sun |
| Fewer waterings asked for than 90 | In who needs the water, or in the price | Ask the ten nearest farmers who did not call; change the price only at the end of the season |
| The drive's flow is more than 10% off the meter | In using the drive as a meter | Bill from the water meter alone, and keep it in every kit |
| Fewer fields finished than 63% | In the plan or in the pipe losses | Compare with the owner's old way of selling, fortnight by fortnight |
| Flour below 1,410 kg | In how much grain there is | Take the mill out of the income shown to the next owner |
| Anybody is hurt, or nearly | In the machine | Stop at once, disconnect the kit, and do not start again before an engineer has signed |

## Ten pumps: does the planning help?
One pump can show that the kit works. It cannot show that planning beats selling by the hour, because it may just be a good village.
We asked the simulation how many pumps are needed to see the difference it predicts itself.

| Design | Pumps | Chance that the trial shows the difference |
|---|---|---|
| Half of the pumps planned, half selling by the hour | 10 | 37% |
| The same | 20 | 64% |
| Every pump changes between the two each fortnight, and a coin decides how it starts | 6 | 63% |
| **The same** | **10** | **85%** |

So we take the last one: ten pumps, each compared with itself. Farmers who have paid keep their water when the way of selling changes. The
test, the measure (waterings finished in time) and the number of pumps are fixed here, before the trial.
After each change the first 3 days are not counted, here and in the table. In a village habits may last longer than that; the simulation cannot tell us.

## Money
- One kit: about ₹1,46,000 with 18% GST; [part by part](schneider/design-pack.md). Ten kits: about ₹14.6 lakh at list prices.
- The farmer pays ₹3.50 per m³ from the first day, because free water would tell us nothing about the price.
- Water that did not come stays owed: it comes first the next morning, or the money goes back. The meter decides, not the plan.
- Who pays for the first kit is open: it is the first thing we ask for.
- The owner must not lose by taking part. Someone who sells by the hour today takes in ₹34,000 to ₹45,000 from water in these months,
  more than we expect from water alone; the mill and the cutter have to make up for it. The trial's budget therefore holds a reserve for
  the difference to last year's log.

## Fairness, data and safety
- The owner's page and the farmers' sheet are in Hindi, read aloud before anybody signs or books. Anyone may leave on any day.
- We store name, phone, field size and crop. Receipts that others see carry a number and not a name.
- A tenant books like an owner. We publish what share of their need both get.
- The red button on the cabinet cuts the motor's power by wire. The operator's phone can stop it too, and then
  nothing starts again until a person has looked (`test_a_stop_command_holds`).
- The mill gets a belt cover before the first start.
- When the trial ends the owner chooses: keep the kit, or have the old controller connected again.

## What we still need
A partner with a pump, one engineer's review, supplier quotes, and speakers of Maithili and Bhojpuri for a day.

<sub>Written by `make publish` from `reports/pilot.json` (`make pilot`), `reports/proof.json` and the parts list.
Trial test: one-sided exact permutation test at 5%, on the share of waterings finished in time.</sub>
