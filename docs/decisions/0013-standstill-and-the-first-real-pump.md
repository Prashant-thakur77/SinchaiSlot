# 0013 After a standstill the day is planned again, and the first real season is written down before it happens

## When the machine stands still
Before this, a drive fault or a stop left the plan as it was. The farmer whose half hour passed lost the water, paid for or not, and
nobody told them.

| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| A stop button in the operator's app | The operator, when something is wrong at the mill | One press, no question | The phone may be in a pocket; the red button on the cabinet stays the first choice | Built. Starting again asks one question: is everybody away and the cover closed? |
| Plan the rest of the day again when it runs | The farmer who lost time | They get the next free sun, before the mill; other farmers keep their times | The mill grinds less that day | Built (`solve_plan(cause="standstill")`) |
| Call the waiting farmer twice | The same farmer, who would otherwise walk to a dry field | "It has stopped, your water is owed to you", then the new time | Two more calls, in Maithili and Bhojpuri not yet read by a native speaker | Built. If the sun is gone the second call says: first in line tomorrow |

## The first season
| Question | Options | Decision |
|---|---|---|
| What should one real pump show? | A promise in words, or limits for each number | Limits: the middle eight in ten of the simulated village-years, March to May (`make pilot`). Outside them we were wrong |
| How do we show that the planning helps, and not a good village? | Five pumps against five; twenty pumps; every pump changing sides each fortnight | Ten pumps that change sides. By our own simulation they show the difference 85% of the time, five against five 37% |
| What about habits after a change of sides? | Count every day, or leave some out | The first three days are left out, in the plan and in the calculation |

The chances come from the same simulation the trial is meant to test. If real villages differ more than our simulated ones, more pumps are needed.
