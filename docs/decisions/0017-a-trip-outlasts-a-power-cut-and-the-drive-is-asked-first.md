# 0017 A trip outlasts a power cut, the drive is asked before a start, and a stop is where the hands are

## In the controllers
| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| The reason for a trip is saved like a stop | Whoever comes in the morning after a contactor stuck at sunset | Before, a power cut forgot it: the drive loses its fault without power and a contactor that sticks now and then looks healthy | Somebody has to reset also when nothing is wrong any more | Built in both controllers, for every trip: drive fault, dry well, contactor, wrong setting |
| Too little sun for the drive (USF) is no trip | The operator, who would have to reset it every morning | It clears by itself (PKR47019 p.160) | None | Built. The pump goes on by itself, a mill or cutter waits for a person |
| The contactor of the running motor is watched | Everybody at the machine | With output phase loss set for contactors (OPL = OAC, PKR47019 p.173) the drive no longer reports a motor that is cut off | None | Built |
| The settings of the drive are read before every start | The electrician, and the owner of a drive somebody has changed | From the factory the solar drive ignores Modbus and does not stop for a dry well | Some fifteen reads before a start | Built. The first wrong one is named in an event. What stands on the motor's plate cannot be checked |
| Events that nobody has taken yet are kept on disk, and a run that a power cut ends gets its own receipt | The farmer, and whoever checks the ledger | Before, the Python controller lost them, and the next receipt of the booking carried water that its hours could not have given | One event may come twice, which the platform ignores | Built in Python. The firmware had the events in flash already and now closes the run too |
| A press of the ready button counts for 2 minutes, not 15 | The person whose hands are in the hopper | After a quarter of an hour somebody else may stand there | Nobody can press early and go away. That is the point | Built. We found no reason for more: the changeover takes under a minute and begins after the press |

## In the box
| Change | Why |
|---|---|
| An emergency stop and a switch with a padlock at the mill and at the cutter, in series with the cabinet's button | The manual asks for a stop within reach (PKR47019 p.84). The cabinet can be 25 m away |
| All of it in the one wire to the drive's STO input | One chain is easy to check. The price: while one machine is locked for work, the pump stands too |
| The current on the motor's plate decides which drive is ordered | Our 8.1 A were an assumption. The Indian standard allows a 5 HP motor 10.0 to 10.6 A, and a solar motor we found takes 12.8 A. The 4 kW drive carries 9.3 A in the hot cabinet |
| A driver chip before the relays, and a blocking diode before the drive | A pin cannot switch 24 V. The manual asks for the diode where a load with inertia is slowed down on solar power (p.135) |

## Not built
- A second controller or a safety relay. The STO input takes one wire, and a chain of contacts in it needs neither. (The relay came later: note 0018.)
- A brake for the stones. How long they turn after a stop has to be measured first.
- Checking the numbers from the plate. The controller does not know the plate; the electrician does.

## Still open
- All of this ran on a simulated drive, the firmware in an emulator. Nobody has read these settings from a real Altivar Solar.
- Whether the drive's own dry-well stop works while it follows the sun is a question for Schneider (`docs/schneider/design-pack.md`).
