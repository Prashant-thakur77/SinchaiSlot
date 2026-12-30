# Bench firmware

Two ESP32 boards for the real small pump: `src/controller.cpp` (board A) and `src/drive.cpp` (board B). How to load, set up and show them: [docs/bench.md](../../../docs/bench.md).

This is not what is on the boards now. They run Harsh's sketches from `Kit/`, and the app listens to them with `make bench-usb`. Load this only after his take is filmed.

| | A, controller | B, in place of the Altivar |
|---|---|---|
| RS-485 receive / transmit / direction | 16 / 17 / 4 | 16 / 17 / 4 |
| I2C data / clock | 21 / 22 display | 21 / 22 INA219 |
| Keypad rows; columns | 13, 14, 18, 19; 23, 25, 26 | |
| Pump MOSFET | | 25 |
| Flow sensor, float switch | | 27, 33 |
| Sunlight knob, solar panel | | 34, 35 |

The relay to the mill (32 on B) is not driven, so it stays on the pump. This model shows the pump only.

A includes `../firmware/src/main.cpp` as it is. A change there is a change here.
On USB (115200 baud) A understands `status`, B understands `help`.
