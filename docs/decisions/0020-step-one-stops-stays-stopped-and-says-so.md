# 0020 Step one stops, stays stopped, and says so

## At the pump
| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| Beside another maker's controller the pump stays off after the red button is let go, until somebody resets it | Whoever pressed it, and the next person at the pump | Before, our box let the pump start again as soon as the button was out | A second contact, an input module and two more wires: about ₹342 | Built. The same input stops the pump when its wire breaks |
| No power switch hangs on the red button | The electrician | A stop button on an input of another maker's controller is no safety function, and the sheet says so | The controller stays live after the button | Whoever works on the pump opens an isolator and puts a padlock on it |
| A dry well is found in weak sun too: five minutes without water, a rest, and after the third rest somebody has to look | The pump, which burns without water | The old rule asked for 1.5 kW, and a pump that runs dry in weak sun takes less | On a foggy morning it may call somebody for nothing | Built. A wasted walk costs less than a pump |
| The box says when the pump goes on after a stop | The operator | A relay contact that has welded looks like a pump that obeys | It takes a minute to be sure | Event `controller_runs_on` |
| One sheet for the electrician: eight questions before the order, a drawing, what can go wrong, a test for every rule | The electrician and the lender's engineer | Step two had a design pack, step one a list of parts | One no in the questions and the box stays away | [Step one](../schneider/step-one.md) |
| An isolator for 1000 V DC, a shunt that carries 30 A | The electrician | The old list had neither the one nor the rating of the other | Step one costs ₹59,115 and not ₹53,402. The isolator is our estimate: no page we found states both its price and a place for the padlock | In the price everywhere |

## In the cabinet with the drive
| Change | Why |
|---|---|
| The drive's own injection of direct current at the end of a stop is switched off (`ADC`), and a contactor opens only at 0 Hz and below 0.5 A | A contactor for alternating current that opens under direct current draws an arc and can weld |
| A smaller horn, 5 W | With the old one the 24 V supply stood at its limit. The next size up starts only at 250 V from the panels and costs about double |
| The rule for a dry pump is called "partly" in the design pack | The drive's own underload function needs a value measured at the pump |

## On the screen
| Change | Why |
|---|---|
| When the server hangs, a page shows its saved copy after about four seconds and says so. The live answer replaces it when it comes | It used to wait 20 seconds. A server that is down was handled, one that hangs was not |
| The drawing of the drive shows a stuck contactor as closed and in red | The text said "stuck closed" while the drawing showed it open |
| The solar forecast is given as its average miss, 52 W/m² against 70 for yesterday's sun | The 35% we had published compares a score of the whole range. It stands in the small print now |
| The first run on the test conversations stands beside the last one | 99.5% is after fixes. On sentences nobody had tuned for it was 88% |
| Of 334 days of 2026 we could check 206 | The satellite record has gaps, most of them from May to August. The first weeks of the monsoon are hardly tested |

## Not known
- Nothing here has run at a real pump. The rules have run as compiled firmware in an emulator.
- Whether the controllers on Bihar's walls have an input where an open wire means stop. It is the second question on the sheet, asked before anything is bought.
- What the isolator costs, with a place for a padlock.
