# 0012 A stop holds, a motor starts only while the plan still wants it, and the kit works without mains

Putting the mill and the cutter on the real firmware made us read the whole switching path again: controller, contactors
and parts list. This is what was wrong and what we changed.

## At the pump
| Change | Who needs it, and why | For | Against | Decision |
|---|---|---|---|---|
| A stop holds until a person clears it | Whoever pressed stop, perhaps with a hand near the belt | Before, the next booking could start the motor again after 12 seconds | The operator has to go and clear it | Built in the Python controller and in the firmware. It outlasts a power cut (`test_a_stop_command_holds`) |
| The plan is asked again before every start | The person at the mill after their slot has ended | Switching takes seconds; the slot can end meanwhile | None | Built. The motor stays off when the answer is no |
| After any failure all three contactors are checked again | Everybody: a welded contactor would put two motors on one drive | Before, the pump's contactor was trusted because it had been closed last | The next start waits a moment longer | Built. If one contact does not open, nothing runs |
| Contactors open even when the drive does not answer | The operator with a broken drive cable | The drive stops by itself when it hears nothing, then the coils drop | The contacts may open under a little current once | Built |
| A receipt is kept when the stop is not heard | The farmer who has paid | Before, a silent drive could swallow the end of a run | None | Built |
| Power is read as a share of the motor that is running | Anyone who checks the mill's energy | The mill and pump are 3.7 kW, the cutter 1.5 kW: one scale was wrong for the cutter | None | Built in both controllers |

## In the box
| Change | Why | Price without GST |
|---|---|---|
| 24 V supply fed from the panels, not from mains | There is no mains at the pump. The new one starts at 147 V DC, before the drive does | Allowance of ₹8,000, no rupee price found |
| Contactors with 24 V DC coils | The old ones had AC coils | ₹6,315 each at list price |
| One block with two more closed contacts on each contactor | Each contactor needs one closed contact in both of the others' coil circuits, and one for the controller | ₹1,065 each |
| Relays between the controller and the coils | A controller pin cannot carry a coil | ₹572 each |

The kit costs more than we said before. The design pack checks the contacts, the supply's start voltage and the load on
the 24 V side (`reports/design.json`), and `make publish` carries the new price into every page.

## Still open
- Nobody has switched a real contactor with this. The firmware ran in an emulator against a simulated drive.
- The firmware also compiles for the ESP32-S3 board on the parts list. Its 4G part is not written.
- The supply's price needs a quote.
