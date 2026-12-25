"""docs/pilot.md: the plan for the first pump and the twelve after it, with the expected numbers from reports/pilot.json."""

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
    tens = lambda v: f"{round(v, -1):,.0f}"  # noqa: E731
    pct = lambda v: f"{v * 100:.0f}%"  # noqa: E731
    money = lambda v: inr(round(v, -3))  # noqa: E731
    first, note = p["bom"]["first"]["total_rs"], p["bom"]["first"]["notebook_rs"]
    halves, itself, planner = pilot["chance_to_see_the_difference"], pilot["chance_when_each_pump_changes_sides"], pilot["chance_for_the_planning_alone"]
    wider = pilot["band_made_wider_by"]
    promises = e["requests"]["middle"] * p["policies"]["D"]["promised_share"]["p50"]
    fewest = min(max(x["winter_buyers"], x["summer_buyers"]) for x in C.get("field_pumps"))
    tariff = C.get("sinchaislot_tariff_rs_per_m3")
    bar = f"{C.get('pilot_came_back_share') * 100:.0f}%"
    hourly = pilot["sold_by_the_hour"]["finished"]
    rows = "\n".join(f"| {label} | {_band(e[k], f)} | {how} |" for label, k, f, how in (
        ("Hours the pump runs", "pump_h", tens, "The notebook, and the controller's log once it is there"),
        *((f"of these in {name}", f"pump_h_{m}", tens, "The same log") for m, name in MONTHS.items()),
        ("Water pumped, m³", "m3", tens, "The water meter on the outlet pipe"),
        ("Waterings asked for", "requests", tens, "Missed calls and bookings, also those we had to refuse"),
        ("Of these, finished in time from the sun", "finished", pct, "Receipts, and a call to ten farmers a week: did you also hire diesel?"),
        ("Promises kept", "promises_kept", pct, "Each promise against its receipt"),
        ("Farmers pay for water", "paid_rs", money, "The cash book and the payment app"),
    ))
    return f"""# The first pump, and the twelve after it

For the pump owner, the partner on site and the engineer who sign up for this. Nothing here has happened yet. The numbers we expect are written
down now, before anybody goes there, so that the season can prove us wrong.

## What one season has to answer
1. Can the yes be kept in a real village?
2. Do farmers pay, half before the water and half after the harvest, and come back?
3. Does the simulation describe a real village? If not, the numbers in our README are withdrawn and worked out again.

**Two marks decide, and either can be missed.** Of the fields that got a yes, at least 95% are finished in time; we expect {pct(e['promises_kept']['low'])} or more. And of the families that bought once and need water again, at least {bar}
buy again. For the second one we have no data: {bar} is the bar we set ourselves. In the field paper about 70% of the buyers changed the seller from one year to the next.

**What we will not call a success:** a high share of fields finished. We expect {pct(e['finished']['low'])} to {pct(e['finished']['high'])}, and the same pump selling by the hour would finish {pct(hourly['low'])} to {pct(hourly['high'])}. One pump cannot tell the two apart. Twelve can.

**The season runs on a notebook, a water meter and the three rules.** That is the plan and not the emergency exit: in the simulation it finishes {pct(n['notebook']['value'])} of fields. Our phone line takes the calls as soon as ten test
bookings went right, and our box joins when it has passed its tests at that pump. If either of them fails, the season goes on.

The Altivar Solar drive with the mill and the cutter is not in the first season. It runs on a bench with three motors meanwhile, and goes to a village after that.

## Is this the right place?
Every line has to be a yes before anything is ordered. We look for a pump that belongs to a group, stands still for most of the year, and has one person who will run it for a share of the sales. {t('group_pump')[:1].upper() + t('group_pump')[1:]}. {n['group_pump']['how']}.

{t('pumps_that_fit')[:1].upper() + t('pumps_that_fit')[1:]}. So the first weeks go into finding one, by phone. After groups we ask owners whose pump waters only their own land.
In Nalanda 34 public tube wells run by user groups were given solar power from 2012 on. They never gave what they could, because nobody looked after the operator and the money ([field paper]({C.source('field_paper')}), p. 1), and when the grid got better
farmers there went over to electric pumps of their own ([study of 2022](https://www.ceew.in/sites/default/files/ceew-study-on-impact-of-solar-pumps-powered-irrigation-in-chhattisgarh.pdf), p. 3). So we ask those groups what went wrong, and look for our pump where no farm line is in reach.
The {C.get('solar_didi_pumps')} women in Muzaffarpur who each run a 5 HP pump of their own ([report]({C.source('solar_didi_2026')})) water about {C.get('solar_didi_ha_per_pump'):g} ha for {C.get('solar_didi_farmers_per_pump')} farmers and sell their water already. We ask them for advice, and offer the rules and the board; they do not need our box.

**What we tell a group before it signs.** {t('group_choices')[:1].upper() + t('group_choices')[1:]}. {n['group_choices']['how']}. So whoever sells well by the hour, or has a farmer who pays the {inr(n['group_choices']['contract_rs'])}, should go on with that.

| Question | Why it matters | How we find out |
|---|---|---|
| Does a 5 HP solar pump stand there and work? | Step one goes beside its controller | We run it for an hour at noon and measure flow and current |
| Has its controller an input for a remote stop, a float switch for example? Does an open wire there mean stop? This one may be a no | Our relay sits in it, and a dead board or a cut wire has to stop the pump. Without such an input our box stays away and the season runs on the notebook all the way | Its manual, then a wire bridge taken out by the electrician while the pump runs |
| Is there no farm power line within reach of the fields, and none coming this year? | A farm connection is free, and electric water is cheaper than ours | The power company's list of farm feeders and connections for the block, then a walk with the owner |
| Is the pump out of its supplier's care, or do the supplier and the agency agree in writing? | Suppliers of subsidised pumps have to maintain them for five years ([rules, 5.4]({C.source('mnre_kusum_2024')})), and we put another controller on them | The date on the pump's papers. We start with pumps older than five years |
| Was it bought with a subsidy, and may it then sell water to others? | The national rules let water user associations, producer groups and cooperatives set such pumps up for their members, and name grinding and chaff cutting as extra income ([rules, 5.2.4 and 5.2.5]({C.source('mnre_kusum_2024')})). On selling water we found no line in them, neither yes nor no | We ask the state's agency in writing before the season. Until it answers we take a pump that was bought without a subsidy |
| Are there about {n['size']['value']:.0f} ha and 80 families within reach of the pipe? | {t('size')[:1].upper() + t('size')[1:]}. The seven real pumps had {fewest} buyers or more | A list with each field's size and crop. We run the simulation again for it and show the owner the income before anything is ordered |
| Who else sells water there? | Farmers go to the next pump when we say no, or when we ask for the money first | We ask what each pump takes, solar, electric and diesel, before the season and then every week |
| Does the owner want to sell water at a fixed price per m³? | The owner's own field always comes first; the rest is shared | A talk, then one page in Hindi with a signature |
| Is a flour mill or a chaff cutter wanted there, later? | It uses the sun that no field needs | A look, and what people pay for grinding today |
| Is the block not over-used, and the well not falling? | We do not want to sell the last water | The CGWB block list, and the level in the well, measured before the season and every month. We hold the pump to what its fields drew the year before |
| Is the water clean? | {C.get('samastipur_arsenic_blocks')} blocks of the district have arsenic in the ground water ([public health department]({C.entry('samastipur_arsenic_blocks').source_url})), and people drink where water runs | A laboratory test before the season. Until the result is there, a sign: not for drinking |
| Does one mobile network reach the pump? | Bookings come over it; the paid plan runs without it | A phone at the pump, morning and evening |
| Is there one person who will run it for a share of the sales? | Somebody opens the valve and takes cash. A quarter of the sales is about {near(n['hired_operator']['value'], 100)} a month with a mill and less without, so it has to be somebody who works beside the pump anyway | The group chooses; a page with the share, two days of training. Complaints about this person go to the group, by another number |

## Who does what
| Who | Does |
|---|---|
| Owner | Lends the pump, keeps the income, may end it on any day |
| Operator | Opens the valves, takes cash, presses stop, calls us |
| Electrician with a licence | Fits our box and the energy meter, fills in the [test sheet](schneider/step-one.md) and signs |
| Engineer from Schneider Electric | Reviews the [design of step two](schneider/design-pack.md) and looks at the bench test |
| Partner on site | Introduces us, sits in the first village meeting, hears complaints about us |
| We | Run the phone line and the plan, answer when something breaks, publish the numbers |

## Calendar
| Month | What |
|---|---|
| January 2027 | Phone calls to thirty farmers and five groups, the site list, a price for the meter from a supplier |
| February 2027 | One place chosen, the owner's page signed, the mechanical water meter fitted, ten bookings without money |
| March to May 2027 | One pump, one season of paid water by the three rules. Our box joins if its tests are passed. The Altivar Solar kit runs on a bench with a pump motor, a mill motor and a cutter motor |
| June 2027 | The table below gets its third column, in the village first and then in public |
| October 2027 to May 2028 | Twelve pumps, each compared with itself. This also catches the fog weeks and the wheat, which the first season misses |

**If no pump is found by 1 March** we do not pretend. We ask an owner who sells by the hour to let us write down one season of sales, field by field, which no public record shows, and the first season moves to October.

## Steps
| When | What | Done when |
|---|---|---|
| 8 to 4 weeks before | Phone calls and the site list above | One place has a yes on every line |
| 3 weeks before | Meeting in the village, owner's page signed, meter ordered | The page is signed and the group has chosen who runs the pump |
| 2 weeks before | A plumber fits the mechanical water meter. The [board]({LIVE}/board) with the price, the steps and the rules in Hindi goes up | A bucket of known size and the meter agree within 5% |
| 1 week before | Ten bookings without money. People speak to the phone line in their own words | The farmer gets what the call promised; wrong words corrected by a speaker of Maithili |
| Season | {pilot['season']}: paid water. A visit in the first week and then once a month, with the level in the well. The weekly list below | |
| In the season, when it is ready | Our box beside the controller. Taking our relay out of the remote-stop input gives the old pump back in a minute | Every line of the [test sheet](schneider/step-one.md) signed, first of all: press the red button, let it go, and the pump stays off; the flow worked out from the power is within 10% of the meter over ten hours |
| 2 weeks after | Numbers against the table below, in the village first and then in public | The table has a third column |

<img src="img/pump-board.png" width="420" alt="The board for the pump house in Hindi: the number for missed calls, the price of {tariff:.2f} rupees for a cubic metre, the notice that the water is not for drinking, four steps, five rules and what to do in danger">

## What we expect to measure
From the same simulated village-years as in the README ({pilot['village_years']} of them, built on seven real pumps). The lower limits also hold if only
{pct(1 - wider['households_that_do_not_come_yet'])} of the households come in the first season, which is our guess and not a finding. Hours, water and money are {pct(wider['error_at_the_seven_real_pumps'])} wider on both sides, because
the simulation was off by that much at the real pumps. So the limits are wide. Once the land and the households of the real place are counted
we run it again for that place, and publish the narrower limits before the first paid litre.

| {pilot['season']} | We expect | Measured with |
|---|---|---|
{rows}

## What we look at every week
Partner, operator and one of us, ten minutes on the phone, with a number written down for each line. Everybody may pay half before the water and half after
the harvest, from the first day: buyers there are used to paying about {round(C.get('paid_at_watering_share') * 100)}% at the watering and the rest later.

| We count | When it is too many | We then |
|---|---|---|
| Farmers who say the water was short | Two in a week | The partner goes to the field with the farmer the same day and reads the meter there. Water that did not arrive stays owed, whoever is at fault |
| Requests for water in the evening | One in five | Vegetables get the last hours of sun first, and we work out with the group what a tank at the fields would cost |
| Litres at the field against litres at the pump: one field a week, with a drum and a watch | More than 15% lost on the way | The hose is mended or the field moves to a nearer outlet. The farmer pays for what arrived |
| Water on the meter, in m³ times ₹{C.get('sinchaislot_tariff_rs_per_m3'):g}, against the cash book | More than 10% apart | Partner and operator go through the receipts of that week together, line by line. Water sold beside the book is how group pumps usually fail |
| Second halves not paid two weeks after the harvest | One in five | Whoever still owes pays before the next water. Everybody else goes on as before |
| Buyers of last week who watered from another pump this week | One in four | We ask each why and what it cost, and tell the group. It may lower the price from the first of the next month; old and new price stand on the board |
| Fields refused, by size | The same big field twice | It gets the first morning that is free, in two halves if one day is too short |
| Days on which the operator did not come | Two | The group names a second person. If the share is too little for the work we say so in the report, and pay the difference to a day's wage for the rest of the season |
| Bookings a woman made herself, and bookings by tenants | None in two weeks | The partner asks at five doors who does not call, and why |

## What would prove us wrong
| If we see | Then the mistake is | And we |
|---|---|---|
| Fewer than {bar} of the buyers come back | In the price, in the pipe, or in what we promised | Ask everyone who left. Without a reason we can remove, there are no twelve pumps |
| Fewer promises kept than 95% | In the forecast or in the pump curve. (With about {round(promises, -1):.0f} promises one or two broken ones are chance) | Promise less from the next morning on: count on a smaller part of the expected sun |
| Fewer waterings asked for than {tens(e['requests']['low'])} | In who needs the water, in the price, or in trust | Ask the ten nearest farmers who did not call; change the price only at the end of the season |
| The flow worked out from the power is more than 10% off the meter | In letting the power stand in for the meter | Bill only what the water meter counted |
| Fewer fields finished than {pct(e['finished']['low'])} | In the plan or in the pipe losses | Compare with the owner's old way of selling, fortnight by fortnight |
| The water in the well stands lower each month, measured in the morning before the pump starts | In how much the ground gives there | Sell less from that week on, and ask the block office before the next season |
| Anybody is hurt, or nearly | In the machine | Stop at once, disconnect the kit, and do not start again before an engineer has signed |

## Twelve pumps: does the planning help?
One pump can show that the rules can be kept. It cannot show that they beat selling by the hour, because it may just be a good village.
We asked the simulation how many pumps are needed to see the difference it predicts itself.

| Design | Pumps | Chance that the trial shows the difference |
|---|---|---|
| Half of the pumps planned, half selling by the hour | 10 | {pct(halves['10'])} |
| The same | 20 | {pct(halves['20'])} |
| Every pump changes between the two each fortnight, and a coin decides how it starts | 6 | {pct(itself['6'])} |
| The same | 10 | {pct(itself['10'])} |
| **The same** | **12** | **{pct(itself['12'])}** |

So we take the last one: twelve pumps, each compared with itself. Farmers who have paid keep their water when the way of selling changes. The
test, the measure (waterings finished in time) and the number of pumps are fixed here, before the trial.

- **One price on both sides.** In the fortnights sold by the hour, the hour costs what the same water costs in ours, worked out from last month's
  meter. Otherwise we would only learn that people like a lower price.
- **No pump in the trial has a mill.** Otherwise we would measure the mill.
- **What twelve pumps will probably not show:** that our rules beat a fair queue with a price per m³. That difference is smaller, and
  twelve pumps have a {pct(planner['12'])} chance of showing it, sixteen {pct(planner['16'])}. If only the whole package wins, we will say that.

After each change the first {pilot['days_left_out_after_a_change']} days are not counted, here and in the table. In a village habits may last longer than that; the simulation cannot tell us.

## Money
- The first season: a mechanical water meter with its fittings and a plumber, {money(note)}. Then our box for {money(first)}, with a meter it can read by wire ([part by part](schneider/step-one.md)). Together {money(note + first)}. Twelve pumps with the box: about ₹{12 * first / 1e5:.1f} lakh.
  The pipe to the fields has to be there already; to lay one costs {t('pipe')}.
- The bench test of step two: one Altivar Solar kit of {t('kit')} ([part by part](schneider/design-pack.md)). It is the one we ask Schneider Electric for. It passes when the factory's wire bridge at the drive's
  stop input is out, each of the three stop buttons and two lockable switches has stopped a running motor, and each contactor has been made to fail once.
- The farmer pays ₹{tariff:.2f} per m³ from the first day, because free water would tell us nothing about the price. On the phone and on the
  receipt it is one sum for the field, in kattha.
- Water that did not come stays owed: it comes first the next morning, or the money goes back. The meter decides, not the plan.
- Who pays for the first pump is open. It is small enough for a prize, a college or the group itself.
- The owner must not lose by taking part. Someone who sells by the hour today takes in {_band(pilot['sold_by_the_hour']['paid_rs'], money)} from water in these months,
  about as much as we expect ({_band(e['paid_rs'], money)}). The trial's budget holds a reserve for the difference to last year's log.

## Fairness, data and safety
- The owner's page and the farmers' sheet are in Hindi, read aloud before anybody signs or books. Anyone may leave on any day.
- We store name, phone, field size and crop. Receipts that others see carry a number and not a name.
- A tenant books like an owner, and anybody in the family may book. We publish what share of their need both get, and how many of the bookings a woman made herself. The simulation says nothing about tenants: it draws them at random, so they fare like everybody else by design.
- The red button on our box opens the remote-stop wire of the controller on the wall, without our software in between. The operator's phone can stop the pump too. Letting the
  button go starts nothing: a second contact tells our box, and it keeps the pump off until the operator has looked and resets it
  (`test_the_red_button_beside_another_makers_controller`). That is an ordinary stop on another maker's input and no safety function.
- So whoever works on the pump, its cable or the box first opens the isolator in the cable from the panels and hangs their own padlock on it.
- An electromagnetic water meter needs a pipe that stays full; ours goes into a low or rising piece, with its empty-pipe alarm on. A meter by which water is sold may have to be checked and
  stamped by the state's Legal Metrology office. We ask that office before the first paid litre.
- Moving pipes and opening the bund is the farmer's own work, as today; nobody works at the electric side but the electrician.
- When the trial ends the owner chooses: keep our box, or have it taken off the wall.

## What we still need
A partner with a pump, one engineer's review, supplier quotes, and speakers of Maithili and Bhojpuri for a day.

<sub>Written by `make publish` from `reports/pilot.json` (`make pilot`), `reports/proof.json` and the parts list.
Trial test: {pilot['test']}.</sub>
"""
