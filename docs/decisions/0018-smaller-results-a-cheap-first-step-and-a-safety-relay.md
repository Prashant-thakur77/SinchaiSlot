# 0018 Smaller results, a cheap first step, and a safety relay

## In the simulation
| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| One soil-water code for the live village and for the yearly comparison | Anybody who compares the phone with the published figures | Two codes gave the same field two different needs | Every published number had to be worked out again | Built (`services/data`, `tests/test_fao56.py`) |
| No watering goes deeper than the roots lack, and the waterings that are bought are spread over the season | A farmer, whose third watering is as real as the first | Before, the fields that buy took their water early, and the busy weeks were too busy | Our lead over a plain queue got smaller | Built. All ways of selling gained, ours the least |
| The water limit is held to the year before the pump joined | A block officer | Held to last year, whatever that was, it could climb from year to year | The limit stops the pump on more days in semi-critical and critical blocks | Built, and the days are published |
| Minutes lost between two fields, for every seller | Anybody who has carried a pipe | Our plan changes fields as often as a queue does | One more row in the table of doubts | In the sweep: everybody loses about the same |
| The seven pumps one by one, a group of 3 ha, and a pump of 3 HP | A small group that thinks of joining | It shows who gains from the planning and who does not | It says that the women's groups of today are too small for us | Shown in the README, on the slides and on the proof page |
| 80% of the expected water is promised | The farmer who hears a yes | On 2022 and 2023 the shares of 80, 90 and 100% finish the same number of fields within half a point | None that the data can show | Kept, because a broken promise costs a farmer more than an honest no |

## In the money
| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| Step one: our controller beside the one that is on the wall, with a water meter and an energy meter and without a new drive | A group that has ₹50,000 and not ₹3 lakh | Bookings, receipts and the dry-well stop do not need another drive | No mill, no fault codes, no speed | Built: parts list, Python and firmware (`old_controller.h`), and the cost page starts with it |
| A notebook and a water meter as the step before it | Whoever does not trust us yet | It finishes as many fields | It earns the owner more than step one, because nobody pays our fee | Shown first |
| Step two priced alone, against what it brings alone | Anybody who buys it | The payback of both steps together hides that the mill takes long to pay for the drive | It is a long payback | Shown. Step two is for a controller that has to be replaced and for places where much grain comes |
| A column with a loan of 10% over 7 years | A group without savings | A payback in years does not say whether the money is there each year | The rate is our assumption | Shown in the README and on the cost page |
| Twelve pumps in the trial, each compared with itself, and no mill among them | Whoever pays for the trial | Six would show the difference in half of the cases, twelve in nine of ten | Dearer than ten | Written into `docs/pilot.md` before the trial |

## At the machine
| Change | Why |
|---|---|
| A safety relay with a manual reset cuts the coils of mill and cutter | Note 0017 said that a chain of contacts needs none. Schneider's safety manual says otherwise for a machine that could start again when the stop is released (NVE50467 p.25, p.74). The pump keeps the drive's own stop input |
| The factory's bridge at the stop input is a line in the wiring, a step for the electrician and a test for each button | While it is in, every red button is dead. Mill and cutter do not start before the drive has reported a stop once |
| Ramps and lowest speed are set and checked for each motor | The bearing of a water-filled motor needs 30 Hz. Below that for 3 minutes the pump rests |
| A sine filter for the pump is a fixed part | The drive can give 908 V between two phases and the motor allows 850 |
| A draft of the risk assessment (`docs/schneider/risk.md`) | A competent person has to change and sign it. Without a guard the mill and the cutter do not run |

## Still open
- Nothing here has run on hardware, and the safety level of the whole stop chain has not been calculated.
- No supplier has given a quote for either step. The energy meter of step one is an allowance.
- Whether the controllers on the walls in Bihar have an input for a remote stop. We look at that first (`docs/pilot.md`).
