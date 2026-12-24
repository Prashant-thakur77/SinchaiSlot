# Surya Planner

Two steps, every morning and again when the sun misses the forecast: decide who can be promised water, then place each
field and machine in the day.

## 1. Who can be promised (`services/planner/sinchai_planner/promise.py`)
A field that gets half its water still needs a diesel pump for the rest. So a field is promised only if the coming days'
sun can finish it before the crop needs it. The rule takes fields by date and, when the days are full, leaves out the
biggest (Moore's rule, which keeps the most fields). It counts on 80% of the expected water. A farmer who is left out
hears it at once, stays on standby for spare sun, and goes first next time. A promise is not taken back to make room for
somebody else. A field that has started is finished before the next one begins, even if the plan had split the hour.

Both choices were made on 2022 and 2023 (`make tuning`, `reports/tuning.json`), before the years we publish were opened:

| 14 village-years of 2022 and 2023 | Fields finished | Half watered | Promises kept |
|---|---|---|---|
| Plain queue, same machines | 77% | 8% | none made |
| Promise everybody, finish nothing first | 71% | 24% | none made |
| Count on 60% of the expected water | 83% | 3% | 99% |
| **Count on 80%, finish what is started** | **83%** | **2%** | **98%** |
| Count on 80%, follow the plan hour by hour | 81% | 4% | 97% |
| Count on all of it | 82% | 2% | 97% |

## 2. The day (`services/planner/sinchai_planner/optimizer.py`)
Two-stage stochastic MILP solved with HiGHS.

**First stage** (run by the edge controller): `x[r,t]` booking r runs in slot t; `m[t]` flour mill; `c[t]` chaff cutter.
**Second stage**, for each solar scenario (P10, P50, P90 with weights 0.3, 0.4, 0.3): water `w[r,t,s]`, energy to the mill,
the cutter and the battery charger.

Constraints: one machine on the drive at a time; water per slot within the pump's flow at that sun; no more water than
the crop needs (FAO-56); the village's groundwater cap in every scenario; a promised field that is due today gets at
least one slot; machines use only what the pump leaves and need their minimum power; operator hours.

Objective, in order of weight:
1. water, weighted by priority: promised fields, fields already started, fields that have waited;
2. the most urgent field in the earliest sun, because afternoon cloud is what the forecast misses most;
3. rupees from the mill, the cutter and battery charging, less Rs 20 for each time a machine starts (live planner).

Water comes first even though the mill earns more per kWh, and the mill waits while any field is unfinished.

## What it is worth
`reports/proof.json` compares it with the same pump and machines run as a plain queue (`C+loads`), with no promise rule
(`D-no-promise`), on yesterday's sun (`D-persistence`) and with a perfect forecast (`D-oracle`). The planner does not
pump more water. It finishes more fields with the same water and leaves fewer half watered, in every village-year we ran.
Most of that comes from the promise and from finishing what is started. The forecast itself adds flour, not fields.

Invariant tests (`tests/test_optimizer.py`, `tests/test_field.py`): cap never exceeded, crop need respected, no double
booking, due fields served, machines never use more than the sun gives, promises only when they fit. Solve times:
`reports/evals.json`.
