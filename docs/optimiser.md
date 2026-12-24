# Surya Planner

Two steps, every morning and again when the sun misses the forecast: decide who can be promised water, then place each
field and machine in the day.

## 1. Who can be promised (`services/planner/sinchai_planner/promise.py`)
A field that gets half its water still needs a diesel pump for the rest. So a field is promised only if the coming days'
sun can finish it before the crop needs it. The rule takes fields by date and, when the days are full, leaves out the
biggest (Moore's rule, which keeps the most fields). It counts on 80% of the expected water. A farmer who is left out
hears it at once, stays on standby for spare sun, and goes first next time. A promise is not taken back to make room for
somebody else.

Water then goes in the order of the promises: the field that has started is finished first, and after it the one that
dries out first. In the yearly comparison the plan below only picks the hours for the machines. On the live day it also
gives each field its hours, in the same order through the weights, and a time that was told to a farmer is held: a new
booking only gets sun that is still free.

The share and the order were both chosen on 2022 and 2023 (`make tuning`, `reports/tuning.json`). The comparison we publish
uses 2024 and 2025.

<!-- tuning table: written by make publish -->
| 14 village-years of 2022 and 2023 | Fields finished | Half watered | No solar water | Promises kept |
|---|---|---|---|---|
| Sold by the hour | 87.5% | 5.8% | 8.2% | none made |
| Plain queue, same machines | 90.2% | 3.9% | 6.0% | none made |
| Our promise in a notebook: last week's water, no optimiser | 93.4% | 1.7% | 5.0% | 99.4% |
| Promise 60% of the expected water, water in the order of the promises | 92.5% | 2.5% | 5.5% | 99.7% |
| Promise 70% of the expected water, water in the order of the promises | 92.6% | 2.1% | 5.0% | 99.8% |
| **Promise 80% of the expected water, water in the order of the promises** | **92.9%** | **1.7%** | **5.3%** | **99.5%** |
| Promise 90% of the expected water, water in the order of the promises | 93.2% | 1.5% | 5.1% | 99.5% |
| Promise 100% of the expected water, water in the order of the promises | 93.3% | 1.4% | 5.1% | 99.2% |
| Promise 80%, water as the plan says hour by hour | 91.8% | 3.5% | 4.8% | 98.9% |
| No yes or no: everybody in the order in which the fields dry out | 94.1% | 3.5% | 2.4% | none made |
| No yes or no, water as the plan says | 87.5% | 11.3% | 1.1% | none made |
<!-- end of tuning table -->

Without a yes or no about one more field in a hundred is finished, because no sun is held back, and twice as many end half
watered. We kept the promise all the same: a farmer who hears no in the morning can hire a pump the same day.

The share is not chosen for the most fields. At 80, 90 and 100% the number of finished fields differs by less than half a
point, which these 14 village-years cannot tell apart. We took the most careful of the three, because a broken promise costs
a farmer more than an honest no.

The notebook is the same rules worked out by hand each morning: last week's water in place of a forecast, no optimiser and
no new plan during the day. It finishes as many fields. The order does that work, and the software keeps it going for a
hundred families by phone.

## 2. The day (`services/planner/sinchai_planner/optimizer.py`)
Two-stage stochastic MILP solved with HiGHS.

**First stage** (run by the edge controller): `x[r,t]` booking r runs in slot t; `m[t]` flour mill; `c[t]` chaff cutter.
**Second stage**, for each solar scenario (P10, P50, P90 with weights 0.3, 0.4, 0.3): water `w[r,t,s]`, energy to the mill,
the cutter and the battery charger.

Constraints: one machine on the drive at a time; water per slot within the pump's flow at that sun; no more water than
the crop needs (FAO-56); the village's groundwater cap in every scenario; a promised field that is due today gets at
least one slot; machines use only what the pump leaves and need their minimum power; operator hours.

Objective, in order of weight:
1. water, weighted by priority: a field already started, then the field that dries out first, then water that is paid for;
2. the most urgent field in the earliest sun, because afternoon cloud is what the forecast misses most;
3. rupees from the mill, the cutter and battery charging, less Rs 20 for each time a machine starts (live planner).

Water comes first even though the mill earns more per kWh, and the mill waits while any field is unfinished.

## What it is worth
`reports/proof.json` compares it with the same pump and machines run as a plain queue (`C+loads`), with no promise rule
(`D-no-promise`), on yesterday's sun (`D-persistence`) and with a perfect forecast (`D-oracle`). The planner does not
pump more water than the queue. It finishes more fields with it in 27 of 28 village-years, because of the order, on pumps with about 13 ha or
more in reach. The
promise leaves fewer fields half watered. The forecast adds flour, not fields.

Invariant tests (`tests/test_optimizer.py`, `tests/test_field.py`): cap never exceeded, crop need respected, no double
booking, due fields served, machines never use more than the sun gives, promises only when they fit. Solve times:
`reports/evals.json`.
