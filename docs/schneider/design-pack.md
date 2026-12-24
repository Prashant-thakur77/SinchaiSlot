# Design pack: one Altivar Solar drive for a pump, a mill and a chaff cutter

For the electrician and the engineer who check the design. Nothing here has been built or tested on hardware yet. Limits are from Schneider's Altivar Solar ATV320 manual, PKR47019.03 (11/2024); temperatures are the coldest and hottest daylight hours at Samastipur in ten years (NASA POWER, 2016 to 2025).

## Wiring, from sun to motor

```
15 panels in one string (5.03 kWp)
  -> DC isolator (A9N61690) -> 25 A gR/gS fuses -> surge protection -> drive ATV320U40N4C412
       |-> 4 A fuse -> 24 V supply DDRH-60-24: contactor coils, controller, water meter, insulation monitor, horn, fan (no mains needed)
       |-> insulation monitor between both poles and earth -> its alarm contact -> drive input set as external error
       |-> battery charger, on the DC side, only when the drive is not tracking the sun
drive output -> K1 pump | K2 mill | K3 chaff cutter   (one closed at a time)
drive <- Modbus RTU, isolated RS-485 -> controller (ESP32-S3) -> 4G
each coil <- relay <- controller, through a closed-when-off contact of each of the other two contactors
each coil <- also: its own closed-when-on contact in series with the drive's relay R2 ("drive running")
emergency stop -> drive STO input, no software in between
water meter pulses, ready button at the mill and the cutter, keypad on the door, clock chip -> controller
horn <- relay <- controller, 5 seconds before the mill or the cutter moves
cabinet, drive, motors and panel frames -> one earth bar; neither pole of the panels is earthed
```

The STO input takes the motor's power away but not the voltage inside the drive: before anybody opens the cabinet, the DC isolator is opened and the drive is left to discharge.

**A contactor never opens under load.** If the controller restarts, its relays drop while the motor still turns. So each contactor holds itself through its built-in closed-when-on contact and the drive's relay R2, which is closed while the drive runs (its factory setting, PKR47019.03 p.128; 5 A at 30 V DC, p.60). The drive hears nothing more from the controller, stops the motor on its ramp after 5 seconds, R2 opens, and only then the contactor drops, without current. The interlock contacts stay in series with both paths. It needs two wires for each contactor and no part.

The drive keeps its inputs, relays and fault settings separately for each of the three motors (NVE41295 p.290), so R2, the external error and the answer to a silent controller have to be set in all three. The controller writes the last one itself.

**First earth fault.** The panel string is not earthed, so a first fault to earth has no way back and a residual current device sees nothing; the manual's advice of a type B device (p.73) is for drives on an earthed mains. An insulation monitor measures the resistance between the string and earth instead, which is how unearthed photovoltaic systems are watched ([OSTI 1313071](https://www.osti.gov/servlets/purl/1313071)). It sees panels, cables and the motor that runs. Its alarm contact goes to an input of the drive that is assigned as external error (ETF, active high, NVE41295 p.341): the motor stops, the controller reports EPF1, and nothing starts until somebody has looked. The contact closes on a fault, so press the monitor's test button at every visit. The monitor on the list has to be rated for at least 778 V DC: ask the supplier.

## Checks

| Check | Result | Limit | Holds | Source |
|---|---|---|---|---|
| Highest voltage from the panels, coldest morning | 753 V | at most 778 V | yes | PKR47019.03 p.121 |
| Working voltage, hottest noon | 454 V | at least 390 V | yes | PKR47019.03 p.121 |
| Current from the panels in short circuit | 11.8 A | below the 25 A gR/gS fuse | yes | PKR47019.03 p.46 |
| Pump motor current at full load, 380 V | 8.1 A | at most 9.5 A | yes | PKR47019.03 p.32 |
| Power at the hottest noon, motor held at its rated current | 3.1 kW at 321 V | at least 90% of the 3.3 kW the sun gives then | yes | sum below the table |
| Contactor size for that current | 12 A (LC1D12BL) | at least 9.5 A | yes | Schneider TeSys D, AC-3 rating |
| Closed-when-off contacts on each contactor | 3 (1 built in, 2 on LADN02) | 2 to block the others, 1 to report | yes | Schneider price list, June 2026 |
| 24 V supply when the sun comes up | on from 147 V | before the drive, 390 V | yes | Mean Well DDRH-60 data sheet, 31 March 2026 |
| Load on the 24 V supply | about 51 W | at most 60 W | yes | our estimate for each part |
| Air inside the cabinet on the hottest day, under a shade roof | 50.4 °C, 9.4 A left | at least the motor's 8.1 A | yes | PKR47019.03 p.23 |
| Voltage lost in the pump cable | 0.6% | at most 3% | yes | design rule |
| Longest motor cable | 40 m | output filter needed beyond 50 m | yes | PKR47019.03 p.73 |

Fifteen of these panels are the most one string can hold; a sixteenth would pass 778 V on a cold morning. Panel values: [335 Wp, 72 cells](https://communityarchive.victronenergy.com/storage/attachments/sp-series-315-350-p72-data-sheet-v3-0-2018.pdf).

**The hottest noon** (47.4 °C in the shade, the panels at 72 °C). The string works at 454 V, and a drive cannot give the motor more than that divided by √2, 321 V. A 380 V motor would need 9.6 A for its full 3.7 kW, more than the motor's 8.1 A and the drive's 9.5 A. So the pump's settings hold the motor at 8.1 A: thermal current ITH (PKR47019.03 p.101) and current limitation CLI, which is 1.5 times the drive's current from the factory (NVE41295 p.272). The motor then gives 3.1 kW and the pump 27 m³/h by our pump curve. The sun alone would allow 3.3 kW and 28 m³/h, because hot panels give less, so the low voltage costs 4% of the water in that hour and less in every cooler one. The mill and the cutter have their own settings in the drive: ITH as on their plates, but CLI as it comes, because they need the higher current for a few seconds to start. A longer string is not possible: 15 panels is the limit on a cold morning. If a motor is bought new, one wound for about 340 V fits this string better: it takes 9.0 A at full load, still inside the drive's 9.5 A.

**Heat in the cabinet.** The drive gives off 111 W (p.55) and the rest about 20 W. The fan moves 160 m³/h, and 3.1 m³/h carry one watt for each degree. Sun on the cabinet adds about 250 W (0.5 m² at 1,000 W/m², half of it taken in by light grey paint): 47.4 + 3.1 × 381 / 160 = 54.8 °C, and the drive may then give only 8.6 A. Under a shade roof a tenth of that sun is left: 50.4 °C and 9.4 A, against the motor's 8.1 A. So the roof is on the parts list.

## Parts and cost

| Part | Reference | Number | Each | Price |
|---|---|---|---|---|
| Solar drive 4 kW 380-500 V | ATV320U40N4C412 | 1 | ₹29,964 | [shop price](https://electrihub.in/schneider-vfd-atv320u40n4c412) |
| Contactor 12 A 3-pole with 24 V DC coil | LC1D12BL | 3 | ₹6,315 | [price list](https://www.shivengineers.in/assets/price-list-pdf/schneider-electric/Switching%20&%20Controlling.pdf) |
| Auxiliary contacts 2NC | LADN02 | 3 | ₹1,065 | [price list](https://www.shivengineers.in/assets/price-list-pdf/schneider-electric/Switching%20&%20Controlling.pdf) |
| Relay 24 V DC with socket | RXG16BD + RGZE05E | 5 | ₹572 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Mechanical interlock | LAD9V2 | 1 | ₹1,430 | [price list](https://www.shivengineers.in/assets/price-list-pdf/schneider-electric/Switching%20&%20Controlling.pdf) |
| 24 V supply from the panels (150 to 1500 V DC) with 4 A fuse | DDRH-60-24 | 1 | ₹8,000 | our allowance, no quote yet |
| Emergency stop | XB5AS542N | 1 | ₹476 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Ready button | XB5AP31N | 1 | ₹383 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Box for the ready button | XALD01 | 1 | ₹985 | [price list](https://das.company/wp-content/uploads/2026/07/IA_Industrial-Automation-Price-List-2026.pdf) |
| Horn | 230 V / 24 V hooter | 1 | ₹500 | [seller's page](https://m.indiamart.com/electrocontrolengineers/industrial-hooters.html) |
| Keypad with 16 keys | 4x4 membrane | 1 | ₹55 | [seller's page](https://m.indiamart.com/proddetail/4x4-membrane-switch-matrix-keypad-22559965512.html) |
| Port chip for the keypad | PCF8574T module | 1 | ₹121 | [shop price](https://www.dnatechindia.com/modules/pcf8574t-i2c-io-extension-board-module-buy-in-india.html) |
| Clock chip with battery | DS3231 module | 1 | ₹350 | [seller's page](https://m.indiamart.com/proddetail/ds3231-rtc-module-precise-real-time-clock-22328039191.html) |
| Water meter DN80 electromagnetic | EMF DN80 | 1 | ₹16,500 | [seller's page](https://www.indiamart.com/proddetail/electromagnetic-flowmeter-2849911943097.html) |
| Edge controller ESP32-S3 with 4G and isolated RS-485 | gateway board | 1 | ₹4,500 | [seller's page](https://www.indiamart.com/proddetail/vajravolt-ai-iot-gateway-board-4g-lte-gps-based-on-esp32-s3-quectel-ec200u-rs485-ethernet-2855338467555.html) |
| Enclosure IP54 with filter fan | - | 1 | ₹9,000 | our allowance, no quote yet |
| Shade roof over the cabinet | - | 1 | ₹2,500 | our allowance, no quote yet |
| Insulation monitor for an unearthed DC system up to 778 V | - | 1 | ₹27,000 | our allowance, no quote yet |
| DC isolator 25 A gR/gS fuses and surge protection | A9N61690 + fuses | 1 | ₹7,500 | our allowance, no quote yet |
| Output filter for long motor cable | - | 1 | ₹8,000 | our allowance, no quote yet |
| Cable glands and earthing | - | 1 | ₹6,000 | our allowance, no quote yet |
| Fitting and commissioning | - | 1 | ₹8,000 | our allowance, no quote yet |

Parts with a price we saw ₹80,264, allowances ₹76,000, with 18% GST **₹1,84,391**. Prices seen on 24 December 2026; nobody has quoted. The price of the drive is one shop's, 60% below the price printed beside it, so ask for a quote before counting on it. The pump, its borewell, the panels, the mill and the cutter are taken as already there. The battery charger and its packs are an option and not in this sum; the relay that allows it is.

## India's draft rule for multi-machine controllers

MNRE circulated a draft on 12 August 2026 (313-12/2/2026-S&QC). It is not in force. Where we stand:

| It asks for | Where | Met | How |
|---|---|---|---|
| Several outputs, one machine at a time, electrically interlocked | clause 6, p.10 | yes | Three contactors, one closed at a time: checked by the controller through the auxiliary contacts, and by the wiring of all three coils. Pump and mill also have a mechanical interlock; the chaff cutter's contactor has none |
| No changeover by hand | Annexure II item 2, p.23 | yes | The controller switches; the farmer or owner never touches a contactor |
| Its own settings for each machine | Annexure II item 3, p.23 | yes | The drive stores three motor configurations and loads the right one before it starts |
| Runs dry: stop and report | clause 10.3, p.14 | yes | The drive's underload function (ULF) and a second check in the controller |
| Remote monitoring over GSM, hours and litres | clause 13, p.16 | partly | Readings, energy and litres are sent, and one reading a minute is kept for more than five days without a network. The part that talks to the 4G modem is not written: until then it goes over Wi-Fi, for example a 4G router |
| 150% torque for 30 seconds for mills and cutters | clause 6, p.10 | partly | The drive gives 14.3 A for up to 60 seconds, 150% of its rated current (PKR47019.03 p.32); still to be shown with a loaded mill |
| Voltage slope of 10 V/µs at most, or a clean sine | clause 7, p.10 | no | A drive without a sine filter will probably not meet this. First question for Schneider, below |
| Conversion 94%, tracking 97 to 98% | clauses 5.1 to 5.3, pp.8-9 | partly | To be read from Schneider's test report |
| Two single-phase outputs as well | Annexure I, p.17 | no | Our design has three-phase machines only. Clause 6 and Annexure I of the draft do not agree on this |

## Open questions for Schneider

1. Which sine or dV/dt filter fits ATV320U40N4C412 at 9.5 A, and what does it cost in India?
2. Is there a test report for conversion and tracking efficiency of the solar version?
3. May three motor configurations be switched many times a day? We plan up to six changes.
4. Is a quote possible for the cabinet: drive, isolator, fuses, surge protection, three contactors, interlock, supply?
5. The panel string is not earthed. Do the screws of the drive's EMC filter have to come out, as for an IT mains, and which insulation monitor do you recommend at 778 V DC beside this drive?

## Open on our side

- Nothing in this cabinet has been switched on yet. The first bench test is one contactor made to fail on purpose.
- The firmware compiles for the ESP32-S3 board on the list. The part that talks to its 4G modem is not written; until then it goes online over Wi-Fi, for example a 4G router.
- The 24 V supply, the cabinet, the insulation monitor and the protection are allowances until there is a quote.
- The circuit that holds a contactor until the motor stands is drawn and not tried.
- The keypad does not tell the farmer whether a code was taken: the pump starts when it is their time.
