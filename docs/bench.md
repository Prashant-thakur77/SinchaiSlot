# The real small pump

A farmer books on the call. A person starts a small real pump at the keypad, it runs for ten seconds and stops by itself. The app watches, keeps the evidence with
that one booking, and tells the farmer who calls again what happened.

```
the call → booking B… → the app on the laptop <──USB, listens only── ESP32 A (keypad) ──UART──> ESP32 B ──> the pump
```

This is the way with **Harsh's boards and his tested sketches** (`Kit/`), and the one for the video. Do not load anything else before one complete take is filmed.
Our own firmware, which starts the pump by itself at the booked minute, is [further below](#later-the-pump-that-starts-by-itself).

## Two things to know first
- **Nothing may write to the USB port of board A.** It takes every byte for a pressed key, and `1` and `#` start the pump. The app never writes there. Do not open a serial
  monitor on A and type into it either. Only one program can use the port, so close Harsh's `bridge.py` and the Arduino monitor while the app runs.
- **The app cannot start, arm or stop the pump.** A person does it: at the keypad of A, and with `a` in the monitor of board B.

## Rehearse without boards
`make bench-replay`. A stand-in plays the keypad, the arming and the pump after you link a booking. Everything is marked **REPLAY** and is never saved as evidence. If ports 3000 and 8000
are taken, add `API_PORT=8100 WEB_PORT=3100` to this and to `make bench-usb`.

**On Windows** there is no `make`. Install [Git](https://git-scm.com), [Node.js LTS](https://nodejs.org) and [uv](https://docs.astral.sh/uv/), open a new PowerShell and:
```
git clone https://github.com/Prashant-thakur77/SinchaiSlot.git
cd SinchaiSlot
uv run python infra/demo/table.py --replay
```
The first start fetches Python and the parts of the web app, so do it on a good network. Other ports: `--api 8100 --web 3100`. The same command works on macOS and Linux; `make` only shortens it.
We have not tried it on a Windows computer yet.

## With the boards
The app runs on the laptop that has the USB cable of board **A**. Board B can be on the same laptop or on another one.
1. Open the serial monitor for board B at 115200, and none for A. The motor supply stays off.
2. Start the app **before** arming, because opening the port can restart A: `make bench-usb`, on Windows `uv run python infra/demo/table.py`. With both boards on one laptop, name A:
   `make bench-usb PORT=/dev/cu.…` or `uv run python infra/demo/table.py --port COM9`. To find A's port, pull its cable and see which one disappears.
3. Open the address it prints for the real pump. At the top right it says `USB_A`, and next to the booking `live`. Lift the float once: "Well" changes to low. Then switch the motor supply on.

## The video
| | Who | What | What the page shows |
|---|---|---|---|
| 1 | Farmer | Makes the call, hears the free time and says **"हाँ, बुक कर दीजिए"**. Do not say "कल" (tomorrow): the demo books today. | The booking with its number, "booked on the call" |
| 2 | Operator | **Cash received**, then **Link the next run** | The booking number at the top |
| 3 | Operator | `1` `#` on the keypad, then wait a second | PUMP_LOCKED |
| 4 | Harsh | Looks at the tank and types `a` in the monitor of **B** | PUMP_ARMED |
| 5 | Operator | `1` `#` again, within 15 seconds. `*` stops at any time | PUMP_RUN, seconds, current, pulses |
| 6 | Nobody | The pump stops after ten seconds | DONE, "Close this run" |
| 7 | Operator | Ticks "I saw the water arrive" if that is true, pastes B's `FLOW` and `DIAG` lines, **Save the outcome** | The receipt with the same booking number |
| 8 | Farmer | Calls again: **"मेरी सिंचाई हुई या नहीं?"** | The answer, with the same booking number |

**Two farmers, one pump.** Another farmer who asks on the call for the hour that is taken hears that it is, and is offered another one.

**Low water.** Link the booking again. Lower the float with the motor supply off, switch the supply on (without it board B says CHECK_LINK_POWER), then `1` `#` and `a`: the pump refuses, the page says DRY, and the farmer who calls hears that the water was too low.

## What counts as "the water came"
Only all of these together: the run ended with DONE, a person saw the water, the flow sensor gave pulses, and B's lines fit the run. If one is missing the page says "to be checked", names it,
and the farmer hears that it is being checked. No news for 1.2 seconds is shown as no news. Pulses are not turned into litres: the sensor is not calibrated, so the page says "volume uncalibrated".

A run on the table is not entered as delivered water in the village's accounts. The booking stays open there.

Every line is kept in `data_cache/bench/<session>.jsonl`, in the format of `bridge.py`, and every closed run in `data_cache/bench/runs/`. If Harsh recorded a run with his own `bridge.py`, press
**Read a recording** beside the booking and choose his `.jsonl`. A recording marked REPLAY stays marked REPLAY.

## What to tell the judges
- True: "The farmer's call made this booking. A person started the pump under supervision, and it stopped by itself after ten seconds. The current, the pulses and the reason for the stop come from the boards."
- The boards are joined by a direct wire (UART), not RS-485. The knob stands for the sunlight. An ESP32 stands in for the Altivar drive. Ten seconds stand for the booked hours.
- Not shown, so do not claim it: water or money saved, litres, a start by the app, a real Altivar.

## When something does not work
| You see | Look at |
|---|---|
| "No board on USB" | The cable of A. Some cables only charge. |
| "Two boards are on USB" | Unplug B or name the port of A. |
| The page works, but the monitor of B says its port is busy | The app was given the port of B. Start it again with the port of A. |
| The port is busy | `bridge.py` or a serial monitor is still open on A. |
| Waiting for the first line | B has no power, or the wires A17→B16, B17→A16 and ground. A only repeats what B sends. |
| "to be checked: the USB cable to board A was interrupted" | The evidence has a gap. Film another run. |
| CHECK_LINK_POWER, EXPIRED, NO_FLOW, CURRENT | Harsh's hand-over names each one. Look at the table before trying again. |

## Later: the pump that starts by itself
Our own firmware for both boards runs the booked minutes by the clock: it starts at the booked minute, runs exactly that long and stops, also when the Wi-Fi is gone. It has run in an ESP32 emulator, never
on the real boards. **It replaces Harsh's sketches**, so agree with him first, and keep his so that they can be loaded again.

```
the call → the app on the laptop ──Wi-Fi──> ESP32 A, the controller ──RS-485 or direct wires──> ESP32 B, in place of the Altivar ──> the pump
```

`make bench-sim` plays both boards. In its window you can type a code, `dry` or `wet` (the float switch) or `0` (reset).

The first build downloads the ESP32 tools (some gigabytes), so do `make bench-build` at home. Harsh's direct wires can stay as they are.

1. **Load the boards.** Plug in only B: `make bench-flash-b`. Plug in only A: `make bench-flash-a`. If uploading does not begin, hold BOOT on the board while it says "Connecting".
2. **Try B alone.** With B on USB, `make bench-monitor`, then type:
   - `status`: float, flow, current. Lift the float by hand and look again. If it is the wrong way round: `set float 2`; without a float switch: `set float 0`.
   - `run 60 5`: the pump runs for 5 seconds at 60 %.
   - `cal`, `run 100 60` into a measuring jug, then `cal 850` when there are 850 ml in it. Now the litres are right.
   - `set maxma 500`: about one and a half times what `status` shows while the pump runs. Above it the pump is stopped as stuck.
3. **Tell A the Wi-Fi.** With A on USB: `make bench-setup`. It asks for the name and the password of the Wi-Fi and gives A the address of this laptop. Once is enough
   for one Wi-Fi. The ESP32 needs **2.4 GHz**; on an iPhone's hotspot switch on "Maximise Compatibility". Laptop and board have to be in the same Wi-Fi.
4. **Start:** `make bench`, and open the address it prints for the real pump. When macOS asks whether Python may accept incoming connections, allow it, or A cannot reach the app.
5. All lights under "Connected?" are green. Press **Test run without a booking**.

### Its video
1. On the farmer phone, make the call and book.
2. On the page "Real pump on the table" the farmer stands at the top, marked "booked on the call". Press **Cash received**, then **Send to the pump**. It counts down to the next full minute.
3. The pump starts at that minute, by the clock of board A. The page and the display count down, and the litres count up.
4. It stops by itself, and the receipt appears.

Three more that show it well:
- **Pull the network** (switch the hotspot off) while the pump runs. It still stops on time, because A has the plan and a clock. What happened is sent when the network is back.
- **Tick "Locked until the code is typed"** and do not press Cash received first. The pump waits until the 9 digits and # are typed on the keypad. The page shows the code after Cash received.
- **Lift the float.** The pump stops within about a second and stays off until somebody presses "I have looked at it: reset".

### When it does not work
| You see | Look at |
|---|---|
| "The controller is not connected" | Same Wi-Fi? 2.4 GHz? Did you allow incoming connections? `make bench-monitor` with A on USB and type `status`. A public or college Wi-Fi often keeps devices apart: use a hotspot. |
| "The controller does not hear the drive", display "NO DRIVE" | Is B powered? A and B of RS-485 swapped? Common ground? GPIO 16, 17 and 4 on both boards. `status` on B says how many requests it heard. |
| "Stopped: …" | What it names. Then "I have looked at it: reset". |
| The pump hums and does not turn | `run 100 5` on B, the 5 V supply, the MOSFET. |
| No litres | `status` on B while it runs: do the pulses rise? Is the arrow on the sensor in the direction of the water? |
| "Port 1883 is in use" | Another message broker is running on this laptop. |

## How it works
| Step | Where |
|---|---|
| Starts the app for Harsh's boards | `infra/demo/table.py` |
| Harsh's boards: reads the lines, joins a run to a booking, decides what is proven | `services/api/sinchai_api/bench_usb.py` |
| Their page | `apps/web/src/app/(app)/bench/UsbBench.tsx` |
| The page for our own firmware | `apps/web/src/app/(app)/bench/page.tsx` |
| Turns a booking into a plan of minutes, watches it, writes the receipt | `services/api/sinchai_api/bench.py` |
| Message broker on the laptop | `services/edge/sinchai_edge/broker.py` |
| Board A: pins, keypad, display, set-up; includes the controller unchanged | `services/edge/bench/src/controller.cpp` |
| Board B: registers and states of the Altivar, the pump, its protection | `services/edge/bench/src/drive.cpp` |
| Both boards simulated | `services/edge/sinchai_edge/bench_twin.py` |

With our own firmware:
- **Who stops the pump.** Board A, by its own clock. If A dies, B stops 5 seconds after the last message, as an Altivar is set to do. If B dies, the MOSFET has no signal.
- **Nothing unpaid runs.** Plans, times and resets are signed. A changed or old one is refused.
- **The receipt** counts the share of the booked time that the pump really ran, in the size of the village. The litres of the table are shown beside it and never mixed in. When the sensor counted no
  water there is no receipt.
- **The broker** is open to the Wi-Fi, so it has a random password, made once in `data_cache/bench.password`.

## Tests
`tests/test_bench_usb.py` compiles Harsh's unchanged sketches on this computer, joins them, presses the keys and lets the app listen. `make bench-replay` with `apps/web/e2e/bench-usb.spec.ts` runs the whole film in the
browser. A real board has not been connected to the app yet.

`make bench-check` builds the firmware and runs both boards in an ESP32 emulator, joined by their cable and driven by the app: the start on the minute, the stop without a network, the code, the empty
well, a dead controller and a stuck pump. It needs Espressif's `qemu-system-xtensa` (`ESP32_QEMU=<path>`). The emulator has no Wi-Fi, display, keypad, pump or sensors. Those are first tried on the
real boards, with steps 2 to 5 above.
