# 0023 The morning after

Most yeses are not for the day of the call: "the whole field by Monday", "we will call at 6 tomorrow morning with the hour". Until
now the running village stopped at midnight, so nobody could see whether such a sentence was kept. A field that was paid for, due
that day and dry at sundown was not told anything.

| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| At sundown whoever paid and got too little is called: how much came, how much is left, by which day | A farmer who stands at a dry field in the evening | They hear it from us, and in time to look for another pump, with the money back | One more call on a bad day | Built (`morning.evening`). Not when less than 2 m³ are missing, and not twice |
| The next morning: open bookings go on under their own number and code, and each farmer is called at 6 with the hour | Everybody whose field is not full in one day | The sentence that the phone has always said is now true | More state to carry over | Built (`morning.next_morning`) |
| Those who ring that morning are answered behind everybody who holds a promise | Whoever was told yes yesterday | The rule of the yearly comparison, from the same code | A caller with a small field may hear no because of yesterday's big one | Built |
| A farmer who heard no and can still wait comes before the new callers, and is called when there is room | The one left out yesterday | Nobody is left out twice if it can be avoided | They are called and not booked: a booking needs a yes | Built |
| Whoever heard no because the field is too big is called once about the part that can still be done | The farmer with 22 kattha that are due today, while the pump has a free day | Water goes to a crop and not to the mill, and the farmer hires a pump for less | One more call; the field stays half wet if nothing else comes | Built (`_offer_parts`). One call for a watering, the first farmer of each pump, and only for a quarter of the field or more. Nobody is booked by it |
| The two pumps next door write a receipt for the water they gave | Their farmers and the group | Until now their fields stayed at 0 m³ all day | It is their plan on the sun that came, not a second simulated drive | Built (`Neighbour.ran`) |
| A field is cut in two only when that brings 10 m³ more | Whoever carries the pipe | Carrying it to another field and back takes about 20 minutes, which is 10 m³ at full flow | On paper a zigzag gives a little more water | Built (`PIECE_M3`). The first plan of the demo day stays the same; Ramesh is now told half past 11 to 3 and not to 4 |

## Which days
The six days after the demo day, as they come in the calendar, with their real sun and the forecast of the evening before
(`python -m sinchai_sim.week`). We did not choose them. In this week much of the wheat asks for its last big watering, so there is more asked than
the sun can give. A third of the waterings are asked for at our pump, as around the seven logged pumps, and which ones is drawn once.

## Seven days in a row
`python -m sinchai_api.week_script` plays them without a break, stops the server at noon on the fourth day and starts it again. The
farmers are simulated; the phone, the plan, the controller, the drive model and the receipts are the running code. The result is in
`reports/week_live.json`: 19 yeses, 15 of them due within the week, 14 finished by the day that was told. The one that was late was due on the
evening of the demo day, whose cloud took the most water of any dry day in two years. Its farmer was told so that evening. 12 callers heard no.

One week is too little to measure how often a promise is kept; the yearly comparison does that. This shows that the running app does not lose one.

## Still open
- The demo ends after seven days.
- A visitor's own village is not kept when the server restarts, only the shared one. The page says so.
- Four bookings of the week are not due yet when it ends, so nobody sees whether they were kept.
