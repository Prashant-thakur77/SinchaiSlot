# 0022 Ask the other owner instead of hiring, and three ways after a no

A farmer who is told no needs the next step at once. Until now the phone "booked" the other pump although nobody had spoken to
its owner, and it understood little of what people say after a no.

| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| The operator asks the owner of the other pump, and the farmer is phoned with the answer | A farmer who would wait for a pump that never comes | Nobody is promised a pump whose owner has not agreed | The answer takes a call or two longer | Built (`ask_seller`, `seller_answer`). The field stays on our list until the owner says yes |
| Three keys after a no: 1 asks the other pump, 2 keeps the place on the list, 3 waters the part that still fits | A farmer who cannot follow a long sentence | Each way out has its own key and its own words | One more key to explain | Built (`agents/told_no.py`) |
| A part is offered unasked only when it is at least a quarter of the field, or when no other pump can come | A farmer with a large field | A tenth of a field helps nobody and hides the real way out | Somebody may want even that. "As much as you can" still gets it | Built (`tools._cannot`) |
| "Who else is there?" reads out up to three pumps with their keys, hours and prices. An owner who said no today is left out | A farmer who has a quarrel with the first owner | The choice is the farmer's | The list is only as good as the operator keeps it | Built |
| "How far is his pump?" is answered in metres from the field | Whoever pays for the pipe | The places are known | It is the straight line, not the way of the pipe | Built |
| Paying after the harvest is heard before a booking too. For the other pump the phone says that its owner decides | A tenant with no cash in March | The terms are read out with their own yes | The other owner's terms are not ours to give | Built (`HarvestOfferIn.price_rs`) |

## What counts as a yes here
A booking still needs a yes from a closed list of words: one unknown word and the phone asks again. To "Shall I ask Bhola
Yadav?" farmers answer in far more ways ("yes son, ask Bhola, the field is cracking"). Asking binds nobody, so here a request
that names the owner, or "the diesel", is enough. A doubt, a condition, a question, another price, another day, another owner
or solar water in the same sentence makes it no yes, and the phone asks again (`consent._asks_the_other`).

## How often it understands
Writers who had seen neither the rules nor the code wrote what a farmer might say after a no. Each set was scored once before
any rule was changed for it:

| Set | Right at the first try | Real yeses understood | Owner asked without a clear yes |
|---|---|---|---|
| 1 | 68 of 110 | 2 of 16 | 0 of 94 |
| 2, after we had learned from set 1 | 60 of 110 | 2 of 16 | 0 of 94 |
| 3, after the rule for a yes was built anew | 114 of 130 | 19 of 24 | 0 of 106 |

More words did not help between the first two sets. The new rule did. The first runs are kept in
`evals/agents/told_no_first_runs.json`; `python -m evals.told_no` scores the rules of today.

## Still open
- The yearly comparison does not count part waterings. It only knows a field that was finished and one that was not.
- The words in Maithili and Bhojpuri have to be read by native speakers.
- No owner of a diesel pump has been asked whether they would take such calls.
