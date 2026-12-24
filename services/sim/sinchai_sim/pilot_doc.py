"""docs/pilot.md: the plan for the first pump and the ten after it, with the expected numbers from reports/pilot.json."""

from __future__ import annotations

from sinchai_schemas import constants as C
from sinchai_schemas.money import inr

from .numbers import near

LIVE = "https://sinchaislot.prashantthakur.dev"
MONTHS = {3: "March", 4: "April", 5: "May"}


def _band(b: dict, fmt) -> str:
    return f"{fmt(b['low'])} to {fmt(b['high'])}"


def render(canon: dict, p: dict, pilot: dict) -> str:
    n, e = canon["numbers"], pilot["expected"]
    t = lambda k: n[k]["text"]  # noqa: E731
    count = lambda v: f"{v:,.0f}"  # noqa: E731
    tens = lambda v: f"{round(v, -1):,.0f}"  # noqa: E731
    pct = lambda v: f"{v * 100:.0f}%"  # noqa: E731
    money = lambda v: inr(round(v, -3))  # noqa: E731
    kit = p["bom"]["total_rs"]
    halves, itself, planner = pilot["chance_to_see_the_difference"], pilot["chance_when_each_pump_changes_sides"], pilot["chance_for_the_planning_alone"]
    wider = pilot["band_made_wider_by"]
    ten = 10 * (kit + p["bom"]["machines_rs"])
    fewest = min(max(x["winter_buyers"], x["summer_buyers"]) for x in C.get("field_pumps"))
    tariff = C.get("sinchaislot_tariff_rs_per_m3")
    rows = "\n".join(f"| {label} | {_band(e[k], f)} | {how} |" for label, k, f, how in (
        ("Hours the pump runs", "pump_h", tens, "The controller's log, and once a month the drive's own hour counter"),
        *((f"of these in {name}", f"pump_h_{m}", tens, "The same log") for m, name in MONTHS.items()),
        ("Water pumped, m³", "m3", tens, "The water meter on the outlet pipe"),
        ("Waterings asked for", "requests", tens, "Missed calls and bookings, also those we had to refuse"),
        ("Of these, finished in time from the sun", "finished", pct, "Receipts, and a call to ten farmers a week: did you also hire diesel?"),
        ("Promises kept", "promises_kept", pct, "Each promise against its receipt"),
        ("Flour ground, kg", "mill_kg", tens, "The mill's own weighing book"),
        ("Hours of the chaff cutter", "chaff_h", count, "The drive, in the cutter's configuration"),
        ("Farmers pay for water", "paid_rs", money, "The cash book and the payment app"),
    ))
    return f"""# The first pump, and the ten after it

For the pump owner, the partner on site and the engineer who sign up for this. Nothing here has happened yet. The numbers we expect are written
down now, before anybody goes there, so that the season can prove us wrong.

## What one season has to answer
1. Does the kit run a real pump, a mill and a cutter from the same panels, safely, from March to May?
2. Do farmers book by missed call, pay before the water comes, and come back?
3. Does the simulation describe a real village? If not, the numbers in our README are withdrawn and worked out again.

**One number decides:** the share of waterings asked for that were finished in time from the sun. Everything else in the table below explains it.

## Is this the right place?
Every line has to be a yes before the kit is ordered. We look first at a pump that belongs to a group and is run by one person who earns from every cubic
metre. {t('group_pump')[:1].upper() + t('group_pump')[1:]}. {n['group_pump']['how']}. After that, owners whose pump waters only their own land.

| Question | Why it matters | How we find out |
|---|---|---|
| Does a 5 HP three-phase solar pump stand there and work? | The kit goes on an existing pump | We run it for an hour at noon and measure flow and current |
| Is there no cheap farm power line within reach of the fields? | Where there is one, electric water is cheaper than ours | The power company's list of farm feeders and connections for the block, then a walk with the owner |
| Is the pump out of its supplier's care, or do the supplier and the agency agree in writing? | Suppliers of subsidised pumps have to maintain them for five years ([rules, 5.4]({C.source('mnre_kusum_2024')})), and we put another controller on them | The date on the pump's papers. We start with pumps older than five years |
| Do we know how many households farm within reach of the pipe? | The seven real pumps had {fewest} buyers or more. With fewer, which is common, we run the simulation again for that number and show the owner the smaller income before anything is ordered | A list with each field's size and crop |
| Does the owner want to sell water at a fixed price per m³? | The owner's own field always comes first; the rest is shared | A talk, then one page in Hindi with a signature |
| Is a flour mill or a chaff cutter within 40 m, or wanted there? | It uses the sun that no field needs | A look, and what people pay for grinding today |
| Is the block not over-used, and the well not falling? | We do not want to sell the last water | The CGWB block list, and the water level measured before and after |
| Does one mobile network reach the pump? | Bookings come over it; the paid plan runs without it | A phone at the pump, morning and evening |
| Is there one person who will run it for a share of the sales? | Somebody opens the valve and takes cash. A quarter of the sales is about {near(n['hired_operator']['value'], 100)} a month, so it has to be somebody who works beside the pump anyway | The group chooses; a page with the share, two days of training. Complaints about this person go to the group, by another number |

## Who does what
| Who | Does |
|---|---|
| Owner | Lends the pump, keeps the income, may end it on any day |
| Operator (Saur Mitra) | Opens the valves, takes cash, presses stop, calls us |
| Electrician with a licence | Fits the kit from the [design pack](schneider/design-pack.md), tests earth and emergency stop, signs |
| Engineer from Schneider Electric | Reviews the design before anything is ordered and looks at the photos of the finished cabinet |
| Partner on site | Introduces us, sits in the first village meeting, hears complaints about us |
| We | Run the phone line and the plan, answer when something breaks, publish the numbers |

## Calendar
| Month | What |
|---|---|
| January 2027 | Two weeks of phone calls to thirty farmers and five groups; the site list; the supplier's quotes |
| February 2027 | Kit fitted, ten test bookings |
| March to May 2027 | One pump, one season of paid water |
| June 2027 | The table below gets its third column, in the village first and then in public |
| October 2027 to May 2028 | Ten pumps, each compared with itself |

**If the kit is not there by 1 March,** the season starts without it. The promise needs a phone, a water meter and somebody who opens the valve: in the simulation the
same rule kept in a notebook finishes {pct(n['notebook']['value'])} of fields. The controller, the mill and the cutter then follow in October. If no pump is found, we write down for one season what a
pump sells by the hour today, field by field, which no public record shows.

## Steps
| When | What | Done when |
|---|---|---|
| 8 weeks before | Site list above, meeting in the village, owner's page signed | Every line is a yes |
| 6 weeks before | Design review, supplier quotes, kit ordered | Quotes replace the allowances in the parts list |
| 3 weeks before | Kit fitted next to the old controller. The old one stays on the wall and can be connected again in an hour. The [board]({LIVE}/board) with the price, the steps and the rules in Hindi goes up | Electrician's sheet signed; each contactor has been made to fail once |
| 2 weeks before | Drive and water meter read side by side for ten hours, at five different speeds | The drive's figure for the flow is within 10% of the meter |
| 1 week before | Ten bookings without money. People speak to the phone line in their own words | The farmer gets what the call promised; wrong words corrected by a speaker of Maithili |
| Season | {pilot['season']}: paid water. A visit in the first week and then once a month | |
| 2 weeks after | Numbers against the table below, in the village first and then in public | The table has a third column |

<img src="img/pump-board.png" width="420" alt="The board for the pump house in Hindi: the number for missed calls, the price of {tariff:.2f} rupees for a cubic metre, four steps, five rules and what to do in danger">

## What we expect to measure
From the same simulated village-years as in the README ({pilot['village_years']} of them, built on seven real pumps). The lower limits also hold if only
{pct(1 - wider['households_that_do_not_come_yet'])} of the households come in the first season, which is our guess and not a finding. Hours, water and money are {pct(wider['error_at_the_seven_real_pumps'])} wider on both sides, because
the simulation was off by that much at the real pumps. So the limits are wide. Once the land and the households of the real place are counted
we run it again for that place, and publish the narrower limits before the first paid litre.

| {pilot['season']} | We expect | Measured with |
|---|---|---|
{rows}

## What would prove us wrong
| If we see | Then the mistake is | And we |
|---|---|---|
| Fewer promises kept than {pct(e['promises_kept']['low'])} | In the forecast or in the pump curve | Promise less from the next morning on: count on a smaller part of the expected sun |
| Fewer waterings asked for than {tens(e['requests']['low'])} | In who needs the water, in the price, or in trust | Ask the ten nearest farmers who did not call; change the price only at the end of the season |
| The drive's flow is more than 10% off the meter | In letting the drive stand in for the meter | Bill only what the water meter counted |
| Fewer fields finished than {pct(e['finished']['low'])} | In the plan or in the pipe losses | Compare with the owner's old way of selling, fortnight by fortnight |
| Flour below {tens(e['mill_kg']['low'])} kg | In how much grain there is | Take the mill out of the income shown to the next owner |
| Anybody is hurt, or nearly | In the machine | Stop at once, disconnect the kit, and do not start again before an engineer has signed |

## Ten pumps: does the planning help?
One pump can show that the kit works. It cannot show that our way beats selling by the hour, because it may just be a good village.
We asked the simulation how many pumps are needed to see the difference it predicts itself.

| Design | Pumps | Chance that the trial shows the difference |
|---|---|---|
| Half of the pumps planned, half selling by the hour | 10 | {pct(halves['10'])} |
| The same | 20 | {pct(halves['20'])} |
| Every pump changes between the two each fortnight, and a coin decides how it starts | 6 | {pct(itself['6'])} |
| **The same** | **10** | **{pct(itself['10'])}** |

So we take the last one: ten pumps, each compared with itself. Farmers who have paid keep their water when the way of selling changes. The
test, the measure (waterings finished in time) and the number of pumps are fixed here, before the trial.

- **One price on both sides.** In the fortnights sold by the hour, the hour costs what the same water costs in ours, worked out from last month's
  meter. Otherwise we would only learn that people like a lower price.
- **The mill and the cutter stand at every pump in both kinds of fortnight.** Otherwise we would measure the mill.
- **What ten pumps will probably not show:** that planning beats a fair queue with a price per m³ and the same machines. That difference is smaller, and
  ten pumps have a {pct(planner['10'])} chance of showing it, sixteen {pct(planner['16'])}. If only the whole package wins, we will say that.

After each change the first {pilot['days_left_out_after_a_change']} days are not counted, here and in the table. In a village habits may last longer than that; the simulation cannot tell us.

## Money
- One kit: {t('kit')}; [part by part](schneider/design-pack.md). A mill and a cutter: {t('machines')}. Ten pumps with both: about ₹{ten / 1e5:.0f} lakh at
  list prices. The pipe to the fields comes on top: {t('pipe')}.
- The farmer pays ₹{tariff:.2f} per m³ from the first day, because free water would tell us nothing about the price. On the phone and on the
  receipt it is one sum for the field, in kattha.
- Water that did not come stays owed: it comes first the next morning, or the money goes back. The meter decides, not the plan.
- Who pays for the first kit is open: it is the first thing we ask for.
- The owner must not lose by taking part. Someone who sells by the hour today takes in {_band(pilot['sold_by_the_hour']['paid_rs'], money)} from water in these months,
  more than we expect from water alone; the mill and the cutter have to make up for it. The trial's budget therefore holds a reserve for
  the difference to last year's log.

## Fairness, data and safety
- The owner's page and the farmers' sheet are in Hindi, read aloud before anybody signs or books. Anyone may leave on any day.
- We store name, phone, field size and crop. Receipts that others see carry a number and not a name.
- A tenant books like an owner. We publish what share of their need both get.
- The red button on the cabinet cuts the motor's power by wire. The operator's phone can stop it too. Letting the
  button go starts nothing: the operator looks first and resets it, and nothing starts before that
  (`test_the_emergency_stop_holds_after_it_is_released`).
- The mill gets a belt cover before the first start.
- When the trial ends the owner chooses: keep the kit, or have the old controller connected again.

## What we still need
A partner with a pump, one engineer's review, supplier quotes, and speakers of Maithili and Bhojpuri for a day.

<sub>Written by `make publish` from `reports/pilot.json` (`make pilot`), `reports/proof.json` and the parts list.
Trial test: {pilot['test']}.</sub>
"""
