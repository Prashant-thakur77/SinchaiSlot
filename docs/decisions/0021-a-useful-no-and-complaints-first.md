# 0021 A useful no, and complaints first

## The no
| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| Another pump is offered only when it can finish the field before the last useful day, and the words say how many hours it needs | A farmer who heard a no and still wants to save the crop | An offer that comes too late is worse than none | Some farmers hear a plain no. They are offered the part of the field that fits | Built (`promise_live.diesel_seller`, `tools._cannot`) |
| "Why not me?" is answered with the sun that is left, the kattha already promised and the last useful day | A farmer who thinks that somebody paid more | It can be checked by anybody who asks | It names how much others got, never who | Built (`questions.after_a_no`) |
| "I can wait two days" is looked up, and a day that can still do it is offered | A farmer whose crop can wait | Before, waiting was never looked at | One more plan for each such question | Built |
| Offers are compared with the cheapest other pump in reach | A farmer who has an electric seller beside the field | "Cheaper than diesel" is no help there | The saving we name can be smaller | Built |
| The made-up village has diesel sellers only | We start only where no farm power is in reach | The village now fits what we say | An electric seller can still be entered, and the comparison is tested with one | Changed (`seed.py`) |

## The complaint
| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| A complaint is written down before anything else is said, with the farmer's words and the booking. The farmer hears what the meter counted and who will ring | A farmer who paid and whose field is dry | The meter counts what leaves the pump, not what reaches the field | Some notes will turn out to be nothing | Built (`agents/trouble.py`). The operator and the owner both see it |
| Whoever got water in the last days and rings again is asked "Is a part of the field still dry?" before we say that nothing is booked or needed | A farmer whose words we do not know | One key is enough to complain | One more question for a farmer who is content | Built (`saathi._still_dry`) |
| A longer sentence with a "not" in it is a "no" only when nothing else in it is understood and a question is open | Everybody | "The water did not all come" was heard as a no | More sentences go to a person | Built |
| Anybody of the family can book, and we note who spoke when they say it | Women who hold the phone while the husband is away | The pilot can count the bookings that women make themselves | Mostly it stays empty, and the accounts say so | Built (`Booking.booked_by`, `/mitra`, `/hisaab`) |

## How often it understands
We wrote 72 sentences of a bad day ourselves. Before the change 18 of them got a right answer. Now all 72 do, but the hand
that wrote them also wrote the rules, so that says little.

So writers who had seen no rule and no code wrote three more sets. Each was scored once before any rule was changed for it:

| Set | Right at the first try | Booked by mistake |
|---|---|---|
| 1: a bad day of any kind | 38 of 60 | 0 |
| 2: short water, and sentences that only sound like it | 39 of 64 | 0 |
| 3: the same, after we had learned from set 2 | 60 of 80 | 0 |

Of the 48 complaints in set 3, 34 were written down at once, 4 led to the question about the dry part, 7 went to a person and 3
were lost. The question now also comes in the places where those 3 were lost. The first runs are kept in
`evals/agents/bad_day_first_runs.json` and `python -m evals.bad_day` scores the rules of today.

## Still open
- On words it never met the phone gets about three of four sentences right at once. The rest has to be caught by the question and by a person.
- The sentences in Maithili and Bhojpuri, ours and those of the test sets, have to be read by native speakers.
- Nobody has tried any of this with real farmers on a real line.
