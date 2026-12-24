# 0010 A promise is kept, one yes is one yes, and the machines run for real

| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| A promised time moves only when the weather changes | A farmer who walked to the field at 7:00 | Trust; every call has one honest cause | The plan is a little worse than one that may reshuffle everybody | Built. A new booking only gets sun that is still free |
| An unpaid time is released half an hour before it starts | The next farmer, and the owner of the mill | The sun is used; the farmer is told and gets the next free time when they pay | Somebody who pays late waits | Built, 30 minutes (`unpaid_release_min`) |
| A closed list of words for "yes" | Farmers, because a booking costs them money | No wrong booking in 303 sentences written to trick it | Many real yeses are asked again | Built. Asking twice costs a key press, a wrong booking costs money |
| Third unclear answer goes to the Saur Mitra | People who do not talk to machines | Nobody is stuck in a loop | Work for the Saur Mitra | Built |
| The edge switches the drive between pump, mill and cutter during the day | The owner; engineers checking the claim | Receipts for every machine add up to the drive's own counter within 2% | Each change costs 15 to 45 seconds of sun | Built. The planner charges itself Rs 20 for a change, so it does not switch back and forth |
| The charger works only when the drive is not tracking the sun | The electrician | Two power trackers never fight on one string | Batteries get less on dull days | Built |

## How well "yes" is understood
Two sets were written without sight of the rule: 237 answers to a morning offer and 200 to an afternoon
offer, in Hindi, Maithili, Bhojpuri and English, in both scripts. First run, before anything was changed:

| Set | Wrong bookings | Real yeses understood at once |
|---|---|---|
| Morning offer | 0 of 173 | 29 of 64 |
| Afternoon offer | 0 of 130 | 13 of 70 |

The misses were read and harmless words were added, so the present scores (`make evals`, `reports/evals.json`) are no
longer blind. The result stays at 0 wrong bookings, also with all punctuation removed. The Maithili and Bhojpuri
sentences still need a check by a native speaker.

## Water early, machines late
The mill and the cutter can wait until evening, water cannot, and afternoon cloud is what the forecast misses most.
When two plans are worth about the same, the live planner now puts water in the earlier sun (`water_early`). The
yearly comparison has the same preference, and keeps the mill waiting while any promised field is unfinished (0011).
