# The first pump, and the twelve after it

For the pump owner, the partner on site and the engineer who sign up for this. Nothing here has happened yet. The numbers we expect are written
down now, before anybody goes there, so that the season can prove us wrong.

## What one season has to answer
1. Do farmers book by missed call, pay before the water comes, and come back?
2. Does our controller keep a pump safely to the plan, beside the controller that is on the wall already?
3. Does the simulation describe a real village? If not, the numbers in our README are withdrawn and worked out again.

**One number decides:** the share of waterings asked for that were finished in time from the sun. Everything else in the table below explains it.

The Altivar Solar drive with the mill and the cutter is not in the first season. It runs on a bench with three motors meanwhile, and goes to a village after that.

## Is this the right place?
Every line has to be a yes before anything is ordered. We look first at a pump that belongs to a group and is run by one person who earns from every cubic
metre. The one group-owned pump in the field paper ran 72 hours a year with an employee and 646 the year after, when one farmer took it on contract. The six pumps of the first year sold 80% more in the second, so this is a part of the reason and not all of it. The first people to ask are the women's groups in Muzaffarpur, the next district: 189 women run 5 HP solar
pumps there ([report](https://yourstory.com/herstory/2026/09/meet-the-solar-didis-turning-sunlight-into-a-source-of-livelihood-in-rural-bihar)). Most of these water about 3 ha for 17 farmers, which is too little for our rules to matter, so we need one with more land in reach.
After that, owners whose pump waters only their own land.

| Question | Why it matters | How we find out |
|---|---|---|
| Does a 5 HP solar pump stand there and work? | Step one goes beside its controller | We run it for an hour at noon and measure flow and current |
| Has its controller an input for a remote stop, a float switch for example? | Our relay sits in it. Without one the season runs on the notebook | Its manual, then a wire bridge taken out by the electrician |
| Is there no cheap farm power line within reach of the fields? | Where there is one, electric water is cheaper than ours | The power company's list of farm feeders and connections for the block, then a walk with the owner |
| Is the pump out of its supplier's care, or do the supplier and the agency agree in writing? | Suppliers of subsidised pumps have to maintain them for five years ([rules, 5.4](https://cdnbbsr.s3waas.gov.in/s3716e1b8c6cd17b771da77391355749f3/uploads/2024/01/20240118413909461.pdf)), and we put another controller on them | The date on the pump's papers. We start with pumps older than five years |
| Are there about 13 ha and 80 families within reach of the pipe? | Our rules finish more fields than a plain queue from about 13 ha within reach of the pump. The seven real pumps had 91 buyers or more | A list with each field's size and crop. We run the simulation again for it and show the owner the income before anything is ordered |
| Who else sells water there? | Farmers go to the next pump when we say no, or when we ask for the money first | We ask what each pump takes, solar, electric and diesel, before the season and then every week |
| Does the owner want to sell water at a fixed price per m³? | The owner's own field always comes first; the rest is shared | A talk, then one page in Hindi with a signature |
| Is a flour mill or a chaff cutter wanted there, later? | It uses the sun that no field needs | A look, and what people pay for grinding today |
| Is the block not over-used, and the well not falling? | We do not want to sell the last water | The CGWB block list, and the level in the well, measured before the season and every month |
| Does one mobile network reach the pump? | Bookings come over it; the paid plan runs without it | A phone at the pump, morning and evening |
| Is there one person who will run it for a share of the sales? | Somebody opens the valve and takes cash. A quarter of the sales is about ₹2,300 a month with a mill and less without, so it has to be somebody who works beside the pump anyway | The group chooses; a page with the share, two days of training. Complaints about this person go to the group, by another number |

## Who does what
| Who | Does |
|---|---|
| Owner | Lends the pump, keeps the income, may end it on any day |
| Operator (Saur Mitra) | Opens the valves, takes cash, presses stop, calls us |
| Electrician with a licence | Fits our box and the energy meter ([parts](schneider/first_kit.yaml)), tests earth and stop, signs |
| Engineer from Schneider Electric | Reviews the [design of step two](schneider/design-pack.md) and looks at the bench test |
| Partner on site | Introduces us, sits in the first village meeting, hears complaints about us |
| We | Run the phone line and the plan, answer when something breaks, publish the numbers |

## Calendar
| Month | What |
|---|---|
| January 2027 | Two weeks of phone calls to thirty farmers and five groups; the site list; a supplier's quotes |
| February 2027 | One place chosen, the owner's page signed, the water meter fitted, ten test bookings |
| March to May 2027 | One pump, one season of paid water. The Altivar Solar kit runs on a bench with a pump motor, a mill motor and a cutter motor |
| June 2027 | The table below gets its third column, in the village first and then in public |
| October 2027 to May 2028 | Twelve pumps, each compared with itself. This also catches the fog weeks and the wheat, which the first season misses |

**The season starts on 1 March with what is there.** The promise needs a phone, a water meter and somebody who opens the valve: in the simulation the
same rules kept in a notebook finish 93% of fields. Our controller joins as soon as it has passed its tests beside the controller on the wall. If no pump is found, we write down for one season what a
pump sells by the hour today, field by field, which no public record shows.

## Steps
| When | What | Done when |
|---|---|---|
| 8 weeks before | Site list above, meeting in the village, owner's page signed | Every line is a yes |
| 6 weeks before | Supplier's quotes, water meter and parts ordered | Quotes replace the allowances in the parts list |
| 3 weeks before | Water meter fitted, and our box beside the controller. Taking our relay out of the remote-stop input gives the old pump back in a minute. The [board](https://sinchaislot.prashantthakur.dev/board) with the price, the steps and the rules in Hindi goes up | Electrician's sheet signed; the stop button, a cut network and a cut supply have each stopped the pump once |
| 2 weeks before | Energy meter and water meter read side by side for ten hours, at five different powers | The flow worked out from the power is within 10% of the meter |
| 1 week before | Ten bookings without money. People speak to the phone line in their own words | The farmer gets what the call promised; wrong words corrected by a speaker of Maithili |
| Season | 1 March to 31 May: paid water. A visit in the first week and then once a month, with the level in the well. A call every week: who said yes and did not pay, and which pump did they use? | |
| 2 weeks after | Numbers against the table below, in the village first and then in public | The table has a third column |

<img src="img/pump-board.png" width="420" alt="The board for the pump house in Hindi: the number for missed calls, the price of 4.00 rupees for a cubic metre, four steps, five rules and what to do in danger">

## What we expect to measure
From the same simulated village-years as in the README (28 of them, built on seven real pumps). The lower limits also hold if only
50% of the households come in the first season, which is our guess and not a finding. Hours, water and money are 13% wider on both sides, because
the simulation was off by that much at the real pumps. So the limits are wide. Once the land and the households of the real place are counted
we run it again for that place, and publish the narrower limits before the first paid litre.

| 1 March to 31 May | We expect | Measured with |
|---|---|---|
| Hours the pump runs | 260 to 800 | The controller's log, from the energy meter in the panels' cable |
| of these in March | 60 to 250 | The same log |
| of these in April | 100 to 310 | The same log |
| of these in May | 60 to 280 | The same log |
| Water pumped, m³ | 5,570 to 15,460 | The water meter on the outlet pipe |
| Waterings asked for | 50 to 180 | Missed calls and bookings, also those we had to refuse |
| Of these, finished in time from the sun | 69% to 100% | Receipts, and a call to ten farmers a week: did you also hire diesel? |
| Promises kept | 99% to 100% | Each promise against its receipt |
| Farmers pay for water | ₹15,000 to ₹51,000 | The cash book and the payment app |

## What would prove us wrong
| If we see | Then the mistake is | And we |
|---|---|---|
| Fewer promises kept than 95% | In the forecast or in the pump curve. (With about 140 promises one or two broken ones are chance) | Promise less from the next morning on: count on a smaller part of the expected sun |
| Every fifth farmer says yes and does not pay | In asking for the money first | Offer half now and half after the harvest to everybody, from the next week on |
| Fewer waterings asked for than 50 | In who needs the water, in the price, or in trust | Ask the ten nearest farmers who did not call; change the price only at the end of the season |
| The flow worked out from the power is more than 10% off the meter | In letting the power stand in for the meter | Bill only what the water meter counted |
| Fewer fields finished than 69% | In the plan or in the pipe losses | Compare with the owner's old way of selling, fortnight by fortnight |
| The water in the well stands lower each month, measured in the morning before the pump starts | In how much the ground gives there | Sell less from that week on, and ask the block office before the next season |
| Anybody is hurt, or nearly | In the machine | Stop at once, disconnect the kit, and do not start again before an engineer has signed |

## Twelve pumps: does the planning help?
One pump can show that the rules can be kept. It cannot show that they beat selling by the hour, because it may just be a good village.
We asked the simulation how many pumps are needed to see the difference it predicts itself.

| Design | Pumps | Chance that the trial shows the difference |
|---|---|---|
| Half of the pumps planned, half selling by the hour | 10 | 37% |
| The same | 20 | 51% |
| Every pump changes between the two each fortnight, and a coin decides how it starts | 6 | 52% |
| The same | 10 | 82% |
| **The same** | **12** | **90%** |

So we take the last one: twelve pumps, each compared with itself. Farmers who have paid keep their water when the way of selling changes. The
test, the measure (waterings finished in time) and the number of pumps are fixed here, before the trial.

- **One price on both sides.** In the fortnights sold by the hour, the hour costs what the same water costs in ours, worked out from last month's
  meter. Otherwise we would only learn that people like a lower price.
- **No pump in the trial has a mill.** Otherwise we would measure the mill.
- **What twelve pumps will probably not show:** that our rules beat a fair queue with a price per m³. That difference is smaller, and
  twelve pumps have a 56% chance of showing it, sixteen 69%. If only the whole package wins, we will say that.

After each change the first 3 days are not counted, here and in the table. In a village habits may last longer than that; the simulation cannot tell us.

## Money
- The first pump: a water meter for ₹19,000, then our controller; both together about ₹53,000 with 18% GST ([part by part](schneider/first_kit.yaml)). Twelve pumps: about ₹6.4 lakh.
  The pipe to the fields has to be there already; to lay one costs about ₹1,20,000 at the price of 2016, where none is laid yet.
- The bench test of step two: one Altivar Solar kit of about ₹2,42,000 with 18% GST ([part by part](schneider/design-pack.md)). It is the one we ask Schneider Electric for. It passes when the factory's wire bridge at the drive's
  stop input is out, each of the three stop buttons and two lockable switches has stopped a running motor, and each contactor has been made to fail once.
- The farmer pays ₹4.00 per m³ from the first day, because free water would tell us nothing about the price. On the phone and on the
  receipt it is one sum for the field, in kattha.
- Water that did not come stays owed: it comes first the next morning, or the money goes back. The meter decides, not the plan.
- Who pays for the first pump is open. It is small enough for a prize, a college or the group itself.
- The owner must not lose by taking part. Someone who sells by the hour today takes in ₹38,000 to ₹50,000 from water in these months,
  about as much as we expect (₹15,000 to ₹51,000). The trial's budget holds a reserve for the difference to last year's log.

## Fairness, data and safety
- The owner's page and the farmers' sheet are in Hindi, read aloud before anybody signs or books. Anyone may leave on any day.
- We store name, phone, field size and crop. Receipts that others see carry a number and not a name.
- A tenant books like an owner. We publish what share of their need both get.
- The red button on our box opens the remote-stop wire of the controller on the wall, without any software in between. The operator's phone can stop the pump too. Letting the
  button go starts nothing: the operator looks first and resets it, and nothing starts before that
  (`test_the_emergency_stop_holds_after_it_is_released`).
- Moving pipes and opening the bund is the farmer's own work, as today; nobody works at the electric side but the electrician.
- When the trial ends the owner chooses: keep our box, or have it taken off the wall.

## What we still need
A partner with a pump, one engineer's review, supplier quotes, and speakers of Maithili and Bhojpuri for a day.

<sub>Written by `make publish` from `reports/pilot.json` (`make pilot`), `reports/proof.json` and the parts list.
Trial test: one-sided exact permutation test at 5%, on the share of waterings finished in time.</sub>
