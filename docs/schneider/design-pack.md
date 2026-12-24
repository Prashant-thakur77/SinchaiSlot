# Design pack: one Altivar Solar drive for a pump, a mill and a chaff cutter

For the electrician and the engineer who check the design. Nothing here has been built or tested on hardware yet. Limits are from Schneider's Altivar Solar ATV320 manual, PKR47019.03 (11/2024); temperatures are the coldest and hottest daylight hours at Samastipur in ten years (NASA POWER, 2016 to 2025).

## Wiring, from sun to motor

```
15 panels in one string (5.03 kWp)
  -> DC isolator (A9N61690) -> 25 A gR/gS fuses -> surge protection -> drive ATV320U40N4C412
       |-> 4 A fuse -> 24 V supply DDRH-60-24: contactor coils, controller, meter, fan (no mains needed)
       |-> battery charger, on the DC side, only when the drive is not tracking the sun
drive output -> K1 pump | K2 mill | K3 chaff cutter   (one closed at a time)
drive <- Modbus RTU, isolated RS-485 -> controller (ESP32-S3) -> 4G
each coil <- relay <- controller, through a closed-when-off contact of each of the other two contactors
emergency stop -> drive STO input, no software in between
cabinet, drive, motors and panel frames -> one earth bar; residual current device type B, 300 mA (p.73)
```

The STO input takes the motor's power away but not the voltage inside the drive: before anybody opens the cabinet, the DC isolator is opened and the drive is left to discharge.

## Checks

| Check | Result | Limit | Holds | Source |
|---|---|---|---|---|
| Highest voltage from the panels, coldest morning | 753 V | at most 778 V | yes | PKR47019.03 p.121 |
| Working voltage, hottest noon | 454 V | at least 390 V | yes | PKR47019.03 p.121 |
| Current from the panels in short circuit | 11.8 A | below the 25 A gR/gS fuse | yes | PKR47019.03 p.46 |
| Pump motor current at full load | 8.1 A | at most 9.5 A | yes | PKR47019.03 p.32 |
| Contactor size for that current | 12 A (LC1D12BL) | at least 9.5 A | yes | Schneider TeSys D, AC-3 rating |
| Closed-when-off contacts on each contactor | 3 (1 built in, 2 on LADN02) | 2 to block the others, 1 to report | yes | Schneider price list, June 2026 |
| 24 V supply when the sun comes up | on from 147 V | before the drive, 390 V | yes | Mean Well DDRH-60 data sheet, 31 March 2026 |
| Load on the 24 V supply | about 34 W | at most 60 W | yes | our estimate for each part |
| Air inside the cabinet on the hottest day | 49.8 °C | full current to 50 °C, less above | yes | PKR47019.03 p.23 |
| Voltage lost in the pump cable | 0.6% | at most 3% | yes | design rule |
| Longest motor cable | 40 m | output filter needed beyond 50 m | yes | PKR47019.03 p.73 |

Fifteen of these panels are the most one string can hold; a sixteenth would pass 778 V on a cold morning. Panel values: [335 Wp, 72 cells](https://communityarchive.victronenergy.com/storage/attachments/sp-series-315-350-p72-data-sheet-v3-0-2018.pdf).

## Parts and cost

| Part | Reference | Number | Each | Price |
|---|---|---|---|---|
| Solar drive 4 kW 380-500 V | ATV320U40N4C412 | 1 | ₹29,964 | [listed](https://electrihub.in/schneider-vfd-atv320u40n4c412) |
| Contactor 12 A 3-pole with 24 V DC coil | LC1D12BL | 3 | ₹6,315 | [listed](https://www.shivengineers.in/assets/price-list-pdf/schneider-electric/Switching%20&%20Controlling.pdf) |
| Auxiliary contacts 2NC | LADN02 | 3 | ₹1,065 | [listed](https://www.shivengineers.in/assets/price-list-pdf/schneider-electric/Switching%20&%20Controlling.pdf) |
| Relay 24 V DC with socket | RXG16BD + RGZE05E | 4 | ₹572 | [listed](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Mechanical interlock | LAD9V2 | 1 | ₹1,430 | [listed](https://www.shivengineers.in/assets/price-list-pdf/schneider-electric/Switching%20&%20Controlling.pdf) |
| 24 V supply from the panels (150 to 1500 V DC) with 4 A fuse | DDRH-60-24 | 1 | ₹8,000 | our allowance, no quote yet |
| Emergency stop | XB5AS542N | 1 | ₹476 | [listed](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Water meter DN80 electromagnetic | EMF DN80 | 1 | ₹16,500 | [listed](https://www.indiamart.com/proddetail/electromagnetic-flowmeter-2849911943097.html) |
| Edge controller ESP32-S3 with 4G and isolated RS-485 | gateway board | 1 | ₹4,500 | [listed](https://www.indiamart.com/proddetail/vajravolt-ai-iot-gateway-board-4g-lte-gps-based-on-esp32-s3-quectel-ec200u-rs485-ethernet-2855338467555.html) |
| Enclosure IP54 with filter fan | - | 1 | ₹9,000 | our allowance, no quote yet |
| DC isolator 25 A gR/gS fuses and surge protection | A9N61690 + fuses | 1 | ₹7,500 | our allowance, no quote yet |
| Output filter for long motor cable | - | 1 | ₹8,000 | our allowance, no quote yet |
| Cable glands and earthing | - | 1 | ₹6,000 | our allowance, no quote yet |
| Fitting and commissioning | - | 1 | ₹8,000 | our allowance, no quote yet |

Listed parts ₹77,298, allowances ₹46,500, with 18% GST **₹1,46,081**. Prices seen on 24 December 2026. The pump, its borewell, the panels, the mill and the cutter are taken as already there.

## India's draft rule for multi-machine controllers

MNRE circulated a draft on 12 August 2026 (313-12/2/2026-S&QC). It is not in force. Where we stand:

| It asks for | Where | Met | How |
|---|---|---|---|
| Several outputs, one machine at a time, electrically interlocked | clause 6, p.10 | yes | Three contactors, one closed at a time: checked by the controller through the auxiliary contacts, by the wiring, and between pump and mill also by a mechanical interlock |
| No changeover by hand | Annexure II item 2, p.23 | yes | The controller switches; the farmer or owner never touches a contactor |
| Its own settings for each machine | Annexure II item 3, p.23 | yes | The drive stores three motor configurations and loads the right one before it starts |
| Runs dry: stop and report | clause 10.3, p.14 | yes | The drive's underload function (ULF) and a second check in the controller |
| Remote monitoring over GSM, hours and litres | clause 13, p.16 | yes | Every minute, stored on the controller when the network is down |
| 150% torque for 30 seconds for mills and cutters | clause 6, p.10 | partly | The drive gives 14.3 A for up to 60 seconds, 150% of its rated current (PKR47019.03 p.32); still to be shown with a loaded mill |
| Voltage slope of 10 V/µs at most, or a clean sine | clause 7, p.10 | no | A drive without a sine filter will probably not meet this. First question for Schneider, below |
| Conversion 94%, tracking 97 to 98% | clauses 5.1 to 5.3, pp.8-9 | partly | To be read from Schneider's test report |
| Two single-phase outputs as well | Annexure I, p.17 | no | Our design has three-phase machines only. Clause 6 and Annexure I of the draft do not agree on this |

## Open questions for Schneider

1. Which sine or dV/dt filter fits ATV320U40N4C412 at 9.5 A, and what does it cost in India?
2. Is there a test report for conversion and tracking efficiency of the solar version?
3. May three motor configurations be switched many times a day? We plan up to six changes.
4. Is a quote possible for the cabinet: drive, isolator, fuses, surge protection, three contactors, interlock, supply?

## Open on our side

- Nothing in this cabinet has been switched on yet. The first bench test is one contactor made to fail on purpose.
- The firmware compiles for the ESP32-S3 board on the list. The part that talks to its 4G modem is not written; until then it goes online over Wi-Fi, for example a 4G router.
- The 24 V supply, the cabinet and the protection are allowances until there is a quote.
