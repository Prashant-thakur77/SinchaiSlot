# Risk assessment: mill, chaff cutter, pump and cabinet

For the person who checks and signs the machine before its first use. This is our draft, written from the makers' manuals and not at a machine. **A competent person has to go through it on site,
change what does not fit, and sign it. Until then the mill and the cutter do not run.** The circuit is in the [design pack](design-pack.md).

How to read the level: ISO 13849-1 asks three questions. How bad is the injury (S1 heals, S2 does not)? How often is somebody there (F1 seldom, F2 often)? Can they get out of the way (P1 yes, P2 hardly)?
The answers give the level that the stop has to reach, from **a** (lowest) to **e**.

| What can happen | Who | Answers | Level needed | What gives it | What is left to do |
|---|---|---|---|---|---|
| **Mill:** a hand between the stones, in the hopper or in the belt while it grinds | Whoever fills in grain; a child beside them | S2 F2 P1, with a guard | **d** | Red button within an arm's length. Two ways to stop: the drive's STO and the safety relay with the contactor | Guards on hopper and belt. Without them nobody gets away in time (P2), which asks for level e, and this circuit does not reach that: **no guard, no start** |
| **Cutter:** the hand is drawn in together with the fodder | Whoever feeds it | S2 F2 P1, with a guard | **d** | The same two ways, with its own red button | A feed chute so long that no hand reaches the rollers, and a cover on the knife wheel. The same rule: no guard, no start |
| **Mill or cutter starts** while somebody dresses the stones or clears the knife | Operator, repairer | S2 F1 P2 | **d** | The lockable switch in the motor's cable with their own padlock, and its contact in the STO wire | One padlock and one key for each person who works there |
| **Mill or cutter starts by itself** when the sun or the power comes back, or when a red button is pulled out | Anybody who has a hand in it | S2 F1 P2 | **d** | The safety relay stays off until somebody presses the blue button beside the machines | The blue button hangs where both machines are in view and no hopper is in reach |
| **Pump:** the motor turns in the borewell; a pipe end jumps when the water comes | Whoever opens the valve | S1 F1 P1 | **a** | STO, and a soft start on the ramp | Fix the pipe end. A pump with an open shaft or a belt counts as a mill |
| **Flour dust:** it harms the lungs of whoever mills every day, and a cloud of it can catch fire | Operator, whoever waits inside | not a question of this level | - | An open side or a window, a cloth cover from the stones to the sack, a mask, sweeping after every day and never blowing it up. No flame and no smoking. The mill's motor is a closed one, and the cabinet with its contactors stands outside the mill room |
| **Battery packs and their charger** (an option, not in our parts list): fire, burns, a short circuit | Whoever carries and connects the packs | not a question of this level | The controller lets the charger run only in spare sun and up to the day's limit. It does not know what a pack does | Packs with a protection circuit of their own and the charger that their maker names. On a stone floor, in the open or in a room of its own, never beside the mill. A pack that is wet, swollen or has fallen is not charged |
| **Cabinet:** up to 778 V DC, as long as the sun shines and for some time after | Electrician; anybody who opens the door | not a question of this level | - | A door with a key, the DC isolator, the insulation monitor | Open the isolator, wait 15 minutes, measure between PA/+ and PC/- (PKR47019.03 p.7, p.17). Only an electrician with a licence |

## What the drive's stop input gives by itself
Schneider's safety manual rates STO alone at SIL 2 and PL d, category 3, with or without a safety relay (NVE50467 p.25, p.72). It takes the torque away in less than 10 ms (p.73). It does not do four things:

- It does not brake (p.24). The stones and the knife wheel run on, and the guard has to stay shut until they stand.
- It does not disconnect: the voltage stays in the drive (p.24).
- It does not keep a machine from starting again when the stop is released. For that the manual wants a safety relay (p.25, p.74), and one where the supply goes and comes back (p.72, note 4). Ours has monitored start.
- Its rating is for the drive only. The level of the whole chain, with buttons, relay, contactors and cable, has to be worked out for the machine (p.74). **That calculation has not been made.** Level d is our target.

## What does not count
The controller, the phone, the 0 and # on the keypad, the ready button and the 5 seconds of horn help every day, but they are ordinary software and ordinary parts. No level rests on them. The same holds
for the check that the drive has reported a stop once: the manual does not approve the drive's status registers for safety (p.60).

## Before the first use
1. The factory's bridge between STO and P24 is out, and the [test sheet](design-pack.md) for three buttons and two switches is filled in.
2. The time until each machine stands is measured and written beside its red button.
3. The guards are on, and somebody has tried with a stick whether a hand could reach the stones or the knife.
4. The level is worked out with the makers' numbers for the parts that were bought.
5. An electrician with a licence has tested earth, isolation and every stop. All of it is done again after every work in the cabinet, and once a year.

| Checked by (competent person) | Licence or qualification | Place and machine | Date | Signature |
|---|---|---|---|---|
| | | | | |
