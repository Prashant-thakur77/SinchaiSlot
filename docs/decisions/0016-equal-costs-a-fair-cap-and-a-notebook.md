# 0016 Equal costs for everybody, a cap that does not push people back to diesel, and a notebook

Checks of our own comparison changed what we publish.

| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| One cost for the people at the pump, whoever sells | Anybody who reads "the owner keeps" | The plain queue used to pay an operator a quarter of all sales while we paid only a helper. On equal terms the queue's owner keeps more than ours | We lose a row of the table | Built (`owner_cash`). Both cases are shown: the owner runs the pump, or an operator gets a quarter of the sales |
| The same promise kept in a notebook, with last week's water in place of a forecast, as one more way of selling | A judge who asks what the software is for | It shows that the rules finish the fields, and not the forecast or the optimiser | It makes our planner look small | Built (`Notebook`) and shown. The software is there to keep the promise for a hundred families by phone |
| Water goes in the order of the promises; the plan picks the hours for the machines | The farmer whose field dries out first | On 2022 and 2023 more fields finished and fewer people told a time for nothing | The optimiser decides less | Built, chosen on those two years only (`reports/tuning.json`) |
| The cap is the larger of what the ground can give the land served and what the same fields drew the year before | A small group, whose fields draw more than 234 mm already | The old cap refused them solar water, and they went back to a diesel pump on the same ground water: nothing was saved | Somebody has to count last year's waterings when a pump joins | Built for safe blocks. In semi-critical blocks last year's water is the cap. In critical blocks we do not start |
| Keep the yes or no, although the same planner without it finishes about one field in a hundred more | A farmer who has to know today whether to hire a pump | Without it about 8% of fields end half watered, with it 2%. A no in the morning leaves time to hire | It costs a few finished fields, because some sun is held back | Kept, and both figures are shown. We no longer say that the promise finishes more fields |
| Diesel counts as saved only on fields that buy water | A buyer of carbon or CSR claims who compares our report with our comparison | The owner's own field had the sun before we came. The receipts already left it out | About a fifth less diesel saved per pump | Built, one function for both |
| All waterings of the village shown beside our pump's | A block officer | One pump gives about a third of them. A cap on it cannot save the village's water | A large red bar on our own slide | Shown in the README and on the slide |
| The hourly seller stops below 40% of the full flow | Anybody who checks the baseline | Nobody pays a full hour for a trickle | It was in the code and nowhere else, and it helps us | Moved to `constants.yaml`, explained, and hourly selling at any flow is in the sweep |
| Farmers who wait 3, 5 or 7 days | Anybody who doubts our 3 days | The lead over a queue gets smaller and stays | One more table | In the sweep, and said in the README |

Not taken: a fee for the plain queue, to make the two owners equal. Nobody runs a service for that queue, so there is nothing to pay for.
