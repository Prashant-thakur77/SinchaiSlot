# 01 / SinchaiSlot · Submission handoff

**31 December 2026 · Harsh + software teammate · P1 bench**

## What we want the judge to remember

A farmer calls for a turn at a shared irrigation pump. The operator sees the booking, checks water availability and starts a supervised run. The farmer can find out what actually happened. The strongest proof is a single booking reference connecting the call, water visibly reaching a plant, a measured run and an honest outcome.

**The product question:** When two people need the same pump, who gets the next turn, what happens if water runs out, and how does the other farmer know? A motor button answers none of those questions. Show the queue, decision and receipt together.

## Message to the software teammate

Please keep the current calling flow and backend. First verify whether a completed call already creates a durable booking or only a transcript. Give me one test booking ID, the existing booking response and the page where you want P1 status. I’ll supply a real pump run, the board log and footage. Use that same ID throughout. You can build against the included replay before my hardware is online.

| Priority | Software owner | Harsh / hardware owner |
|---|---|---|
| P0 | Call or form creates one booking. Show a competing slot and confirmation. Connect read-only bench status. | Preserve working sketches. Film keypad, water, sensor response, stop and final Board B log. |
| P0 | Show run outcome on the booking and a follow-up status lookup. | Keep a physical power disconnect ready. Confirm water, flow count and fault behavior. |
| P1 | Add one useful exception, such as rebooking after low water. | Capture a safe dry lockout and a daylight panel reading. |
| P2 | Cached code, automatic planning, signed receipts or full drive integration only if already stable. | Record separate mill footage. Never rush a live load change. |

**Freeze rule:** Get one complete take before changing firmware. If a feature breaks the working path, restore the saved pair and demonstrate it separately. The API and call-provider source were unavailable for review. Proposed routes and UI below are implementation suggestions.

## 02 / What works and what it means

| Evidence | What we can say |
|---|---|
| OLED, 12-key keypad, two ESP32s | Local interaction and direct bidirectional UART work. Status updates, keypad navigation and reconnection were tested in earlier integration. |
| Float and potentiometer | Position and knob changes register. A DRY lockout was observed. Separately verify cutoff during an active run. |
| Relay and MOSFET | Contact change verified with isolated terminals. Real pump and mill have each run. Current test sketches isolate one load at a time. |
| INA219 | A 220 Ω known load measured about 23 mA. A useful sanity check. Motor transients and billing accuracy remain unverified. |
| Mill after ground fix | 3 s completed. 5.168–5.208 V sampled, 39 mA peak sampled, 40% final PWM. Zero spurious pulses reported on that run. |
| Pump | Harsh confirmed real operation after loading the 10 s test. Capture actual duration, pulses, water and DIAG. A 10 s limit alone does not prove a full run. |
| Daylight | Plan for panel footage tomorrow. Current firmware reads the indoor knob only. A measured panel response and closed-loop control are separate claims. |
| Communications | Direct 3.3 V UART and plain text. The physical RS485 attempt was unsuccessful. No verified Modbus, Altivar, GSM or industrial deployment. |

### What the prototype represents

Bucket = well. Raised tray or plant = field. Small DC pump = irrigation pump. Board A = local kiosk. Board B = motor control and sensing stand-in. The relay selects either the pump or a guarded model mill. A physical charger supplies motor energy. Optional panel readings represent changing sunlight. The target system in the brief uses an Altivar ATV320 and a larger agricultural pump.

### The engineering story worth telling

A first mill run tripped at 4.208 V at 27% PWM. An earlier run showed thousands of phantom flow pulses. A separate reading later reached 6.54 V. A missing common ground was found. After correcting it the mill completed its test with a 40 mV sampled span. Use this as evidence of diagnosing the rig, not a quantified energy saving or proof that grounding caused every fault.

## 03 / Give the call a real job

**Use the existing provider and language flow.** Confirm whether you have inbound calls, outbound reminders, or both. If outbound only, show a web booking followed by an automated confirmation call. Do not call that voice booking.

### One farmer, one conflict, one outcome

1. Use a consenting teammate and a test identity, Ramesh. Ask in Hindi, “मुझे कल सुबह आठ बजे सिंचाई के लिए पंप चाहिए।” Resolve “tomorrow” in Asia/Kolkata. Read the full date back.
2. Collect village or pump, start time and duration. Resolve the farmer via the existing account or operator. If a detail is unclear, ask once more or transfer to the operator. Silence or uncertain recognition must never start a motor.
3. Seed a clearly labelled example booking for P1 from 08:00–08:15. Offer 08:15–08:30 if available. “आठ बजे पंप बुक है। आठ बजकर पंद्रह मिनट का समय खाली है। क्या मैं इसे बुक कर दूँ?”
4. On confirmation, atomically reserve the slot. Read back the date, pump, time and a public reference. For example, “आपकी बुकिंग पक्की है। पंप पी-एक, सुबह आठ पंद्रह से आठ तीस तक। बुकिंग नंबर २७।” Only confirm after a successful write.
5. For filming, create a separate short, clearly labelled bench window starting now. Never silently execute a future real reservation. Link it to the demo reference. Show who confirmed the physical session.
6. When the caller asks “मेरी सिंचाई हुई या नहीं?”, answer from the recorded outcome. If stopped for low water say “पानी कम होने के कारण सिंचाई रुक गई। क्या मैं अगला उपलब्ध समय बताऊँ?” A failed run does not consume a completed slot.

### Software acceptance checks

- A provider retry for the same confirmed intent returns the same ID. Two callers racing for P1 cannot both receive the same time. Check overlap using existing.start < new.end AND existing.end > new.start. Adjacent slots are allowed. Use a per-pump lock or database exclusion in the transaction.
- Authenticate webhooks with the provider’s verification method. Keep secrets server-side. Mask phone numbers, omit real codes and credentials on camera and use consented audio only.
- Send confirmations after commit. Queue failed notifications separately. A failed call must not duplicate a booking, change motor state or erase an existing receipt.

## 04 / Tonight’s shortest integration path

**Keep the tested firmware.** Board B sends samples to A. A mirrors each accepted B line to its own USB port. The supplied Python observer reads A. Board B stays available to Harsh for manual arming and detailed FLOW / DIAG output. The observer cannot command a motor.

### Try the software without the bench

Extract the kit. In its folder open PowerShell with Python 3 installed. Run the following. Use python instead of py if required.

```
py bridge.py --replay --booking DEMO-27
```

Open http://127.0.0.1:8765/ for the monitor and http://127.0.0.1:8765/latest for JSON. Replay is a short synthetic STOPPED example. It ends in STALE. Ctrl+C closes it. Never use replay as live evidence.

### Connect the real bench

1. Disconnect motor power. Identify both COM ports. Close Arduino Serial Monitor for A only. Open the monitor for B at 115200 before any arming. Opening a port can reset a board.
2. Replace COM9 with A’s actual port and DEMO-27 with the booking reference. Use one observer session per run.

```
py -m pip install -r requirements.txt
py bridge.py --port COM9 --booking DEMO-27
```

3. Verify USB_A and a changing knob reading. The observer saves every parsed sample in a local session-ID.jsonl file. Host timestamps are UTC. The reference is entered by the operator. This establishes a manual association and does not authorize the pump.
4. For local FastAPI, proxy GET /latest through your own backend. Poll at 5 Hz and deduplicate by session + seq. The observer binds only to this laptop. A phone, Docker container or hosted backend cannot assume localhost reaches the laptop. For cloud use, run an outbound authenticated uploader on the laptop or show the local monitor next to the app.
5. Any gap over 1.2 s is stale. Show “Last seen” and stop advancing the UI. Do not infer DONE or zero water. If the observer exits, restart it as a new session only while stopped. Keep B’s manual log as the backup.

**Port conflict:** if A says access denied, close its monitor or second observer. If there is no data, check correct port, Board A sketch, B power, crossed UART and common ground. Do not open two readers on one COM port.

## 05 / Data contract and backend tasks

The actual Board A USB format is ASCII at 115200. Between boards it is 19200, 8E1. One status line approximately every 200 ms. This is an observed mill example.

```
B MILL_RUN 0 34 5184 24 40 0
  state    F knob mV mA PWM cumulative_pulses
```

- F0 = closed, assumed wet. F1 = open, treated as dry. Verify with the mounted float. Knob and PWM are separate percentages. PWM is a command, not RPM. Current is signed. Never silently flip its sign.
- B samples INA219 roughly every 40 ms. A receives snapshots. Exact stop samples, run pulses and duration appear only on B USB as FLOW and DIAG. Copy those into the run record. Do not reconstruct peaks from the slower feed.
- Pulses are cumulative since boot. Subtract the start baseline or prefer the FLOW summary. A decreasing counter means reset or rollover. Flag it for review. Pulses without visible flow require investigation. Set litres to null until calibrated.

### Proposed adapter to existing routes

| Operation | Minimum behavior |
|---|---|
| POST /bookings | Reuse existing booking service. Intent ID, farmer alias, pump ID, start and end with offset, explicit confirmation. Return reference or conflict with alternatives. |
| POST /bench/runs | Authenticated operator links a valid booking to P1, device session and pump or mill profile. Return run ID. This records consent to associate telemetry only. |
| POST /bench/events | Accept authenticated batches. Persist source, seq, session, UTC receipt time, booking, run and state. Reject mismatched pump or replay in production. |
| GET /bookings/{id} | Return slot, last sample and freshness, run outcome, receipt and notification status to authorized users. |
| POST /bench/runs/{id}/close | Idempotent finalization with B log, reason, duration and operator observation. Missing evidence yields pending review. |

Use existing equivalents. Do not rebuild the API around these names. For a hosted service send events from a separate local process with a scoped credential. Local polling can miss frames. Reconcile from JSONL and B summaries after the run. Keep mock and live data separate.

## 06 / What the interface should actually show

**One operator screen, one farmer view.** On the operator screen keep the booking ID, pump P1, assigned interval and observed status visible in the same shot. Prefer five real values over decorative gauges.

| Panel | Contents | Common mistake |
|---|---|---|
| Queue | Now / next farmer alias, slot, wait reason, conflict alternative | Promising a slot before commit |
| Local status | Last seen, USB_A, lock, armed, run, fault and reason | Showing green solely because a call succeeded |
| Water | Wet/dry input, pulse delta, physical water confirmation | Reporting raw pulses as litres |
| Power | Bus volts, signed mA, PWM %, plot across start and stop | Calling duty cycle solar generation |
| Receipt | Reference, timestamps, actual duration, reason, pulse count, operator note | Treating a stopped test as delivered irrigation |

### Separate booking and physical state

Booking can move from requested to confirmed, then assigned and reviewed. Device evidence follows LOCKED → PUMP_LOCKED → PUMP_ARMED → PUMP_RUN → DONE or a fault. Only PUMP_RUN indicates the controller has commanded motion. Visual water and credible pulses corroborate delivery. DONE means the bench timer ended. A booking with no observed run cannot be marked served.

### If the connection drops

Disconnect only the laptop’s Internet for a supervised offline demonstration. Keep local USB, common ground and inter-board UART intact. The local observer can still log samples. If the app uploader is implemented, replay unsent records after reconnect, deduplicating by session and sequence. Show one matching receipt. Without that uploader, say “recorded locally” and import manually. Never represent this as verified offline booking authorization.

### Fields for the demo receipt

```
booking_ref, pump_id, run_id, operator_confirmed, source
started_at_utc, ended_at_utc, duration_ms, stop_reason
pulse_delta, litres: null, min_mV, max_mV, peak_abs_mA
water_observed, solar_source, sync_status, evidence_file
```

Use the existing ledger only if it actually records the event. A hash by itself does not establish that water was delivered. Mask farmer details on the public screen.

## 07 / Harsh’s bench runbook

### Preserve the known-good build

Kit firmware folders are snapshots. Keep ControllerA on the keypad ESP32. Use PumpTest10s on B for the main take. MillDiagnostic is a separate B sketch for a separate clip. Flash only with load power physically disconnected. Do not flash all three together. The older relay-test mapping 4/5/# does not apply. Current A uses # to confirm and * or 0 to stop. If the pump already works, leave it flashed.

### Before filming

- Keep electronics, adapters and all joints dry and away from splashes. Secure the hose and guard the mill. Use the low-voltage bench only. Verify external power disconnect and keep it accessible. Check the pump is submerged with a clear intake. Never run it dry.
- Bucket → submerged pump → hose → YF-S401 in arrow direction → outlet above tray or plant → gravity return. Keep lift low initially. Mount float vertically so water falls below its threshold before exposing the pump. Verify wet F0 and dry F1 with motor power off. A loose float wire should read dry. Check the flow count stays still when water is still.
- Open B monitor at 115200. Start observer on A. Wait for handshake. Verify rail with load supply connected, idle near 5 V and current near zero. Keep knob near the tested 34%. Stop if heating, stall, leakage or unexpected movement occurs.

### One supervised take

1. Reserve P1 and type its demo reference into the observer launch command before the run. Verify correct farmer and time on the operator screen. Use a separate demo record for repeated takes.
2. With known-good wiring and stable idle power, press 1 then #. Check PUMP_LOCKED. Wait one second. Harsh sends lowercase a via Board B USB. Expect PUMP_ARMED. Press 1 then # again within 15 seconds. The software teammate must not automate the a command.
3. Show actual water, rising pulse count and PUMP_RUN. The pump test is limited to 10 s. Stop with * if needed. Physical disconnection remains the backup. Copy FLOW and DIAG from B and save the observer file before a reset.
4. For lockout footage keep the pump submerged. With motor power off simulate low level using the float, remove hands, then perform a supervised arming check only if safe. Expect DRY and zero PWM. Do not claim a measured in-run cutoff from this test.
5. Only after stopping and isolating load power, restore MillDiagnostic on B if a fresh mill take is essential. Guard the disc. Use 2#, wait, a on B, 2# again. The limit is 3 s. Prefer existing footage. Clearly label this a separate bench test.

## 08 / Hardware reference and fault handling

| Location | Connections from the working design |
|---|---|
| A | SSD1306 128×64 at 0x3C, SDA21/SCL22. Keypad rows 13,14,18,19 and columns 23,25,26. Keypad, Adafruit GFX and SSD1306 libraries. |
| A ↔ B | A17 TX to B16 RX, B17 TX to A16 RX, common ground. GPIO4 unused. Direct short UART. ESP32 Dev Module with Espressif core 4.0.0 seen in build logs. |
| B inputs | Float GPIO33 to ground with internal pull-up. Flow rising edges on GPIO27 via verified level conditioning. Pot wiper 34, ends 3V3 and GND. Proposed panel ADC 35. |
| INA219 | 3V3 logic, common GND, 21/22 I²C at 0x40. Code assumes R100 shunt. Charger + to VIN+, VIN− to BOTH motor positives. VIN− is a load feed. |
| Load path | Pump negative to NC, mill negative to NO. COM to IRLZ44N drain. Source directly to motor negative supply return. GPIO25 via 220 Ω to gate, 10 kΩ gate to source. Relay GPIO32 HIGH selects mill. |
| Protection | 1000 µF across motor supply with correct polarity. Verify flyback diode per load, stripe to positive. No motor current through breadboard. Join grounds. Isolate positive rails. Verify actual logic rail and USB budget before adding loads. Never feed a 5 V output straight into GPIO27. |

### What to do if the display changes

- DRY or NO_FLOW: stop. Check water, float, hose direction, blocked or air-filled line, signal level and counts. The 10 s build checks two pulses per completed 1.5 s interval. This is a coarse check, susceptible to electrical noise.
- WAIT_STOP / CHECK_LINK_POWER: verify selection, 3 s rest, 0.5 s relay settling, fresh UART, 4.3–5.5 V sampled and idle current magnitude under 30 mA. Never widen limits for a take.
- CURRENT / UNDERVOLTAGE / OVERVOLTAGE: isolate power. Check DIAG, ground, USB cable and load. The 500 mA sampled limit is provisional, not a fuse. INA_ERROR can latch until reset. Check I²C and shunt before restarting.
- LINK_LOST: B drops drive after about 650 ms without PING. A declares offline after 800 ms. Internet loss is different. STOPPED or EXPIRED needs deliberate reselection and arming. No unattended restart.

## 09 / Solar and water evidence

### Daylight plan · reserve this shot for tomorrow

Frame the panel, a hand casting shade, and the live input together. Capture bright → shaded → bright at a fixed angle. Keep the 5 V charger visible in the setup shot. The panel is a sunlight sensor on the bench. Its voltage is a rough proxy. Do not claim measured watts, irradiance or solar-powered pumping from this signal alone.

**Critical integration detail:** the working sketch reads GPIO34, the indoor potentiometer. GPIO35 is absent from its telemetry. Wiring a panel alone cannot change the dashboard. Preserve the pump sketch. For the lowest-risk shot, film panel voltage separately with a meter and show the existing knob-controlled response labelled “simulated sunlight”. If time permits, test an isolated firmware branch that reports panel voltage as a separate field or USB message before wiring it into planning. Keep A’s existing eight-token message intact.

- Follow the assembly guide. Check maximum panel voltage with the panel isolated. The guide’s 30 kΩ upper and 10 kΩ lower divider is conditional on verified maximum below 10 V. Check junction below 2.5 V before connection, common ground and 100 nF to ground. Confirm actual hardware. Never tie the panel to the USB or motor power rails.
- Only label an app value “panel” when reading real samples. Record source, timestamp and millivolts. A measured rise or fall is sufficient for a sensor demonstration. If shade barely changes voltage, use the knob fallback. Label a scheduler change as proposed unless the API actually computes it.
- An adaptive example: preserve the next farmer’s booking, show estimated delay and ask before moving a slot. Avoid repeated replans on transient shadows. Demonstrate actual output changes separately from predicted schedule changes.

### Flow without a calibration detour

Keep calibration off the critical path. Film water reaching the tray, log run seconds and pulse delta, and display “Volume uncalibrated”. If a jug is available, collect one primed run and show the physical mL separately. Do not convert pulses into exact litres without a measured relationship.

Later, repeat at fixed lift and duty. Pulses/L = 1000 × total pulses / total collected mL. Test the factor on a fresh run. Estimated L/min = 60 × litres / seconds. Compare a separate drive-based estimate with the reference if available. Current firmware stops on time or faults. A precise 500 mL budget cutoff and groundwater savings remain future validation.

## 10 / From supervised demo to connected product

### If the app already has MQTT

Inspect services/edge/firmware, config.h, pump_curve.h, platformio.ini, Compose services and the actual broker contract. The proposal mentions FastAPI, Mosquitto and direct device provisioning. Confirm names in the repository. The sketches in the kit do not connect to Wi-Fi. A local adapter can publish actual samples while the physical control remains local.

| Proposed topic | Meaning |
|---|---|
| sinchai/P1/plan | Versioned authorized slot with device, booking, UTC window, allowed load and limits. Require device acknowledgment before showing “delivered”. |
| sinchai/P1/cmd | Scoped cancellation or stop request with ID and expiry. Never retain a run command. Demand acknowledgment and display pending until observed. |
| sinchai/P1/telemetry | Time, sequence, source, state, mV, mA, PWM, raw float and pulses. Keep water volume nullable. |
| sinchai/P1/event | Accepted, refused, started, stopped, fault or receipt. Deduplicate by device, boot session and event ID. |

### Offline access is a distinct feature

The design proposes a nine-digit unlock code for the local operator or Saur Mitra. Today 1# and a implement a bench handshake. A real offline path needs an authenticated cached plan, trusted clock, validity window, one-time code verification, retry limits, persistent use tracking and durable queued receipts. Reject stale plans and replay, including after reboot. Local protections always override permission. Do not place credentials or real codes in the repo or video.

Acceptance test before claiming offline unlock: sync a test plan, disconnect Internet, reject an incorrect code, accept the valid code once, reject reuse, restore connectivity and observe exactly one matching receipt. If unavailable, demonstrate local control while the Internet is off and name it accordingly.

### Industrial roadmap

The brief targets Modbus RTU slave 1 at 19200 8E1. Proposed registers are 8501 command, 8502 setpoint, 3201 status, 3202 frequency, 3204 current, 3211 relative power and 7121 last fault. Confirm units and addressing from the actual drive before industrial use. Direct UART currently carries PING, PUMP, MILL and STOP. The boards never proved RS485 or industrial-drive compatibility. Avoid last-minute protocol migration.

## 11 / Film the submission · 90 seconds

**Keep P1 and the same booking reference visible.** Use a phone screen recording, a locked wide shot of the rig and close shots of the OLED and water. Record the clean audio first. Captions should explain cause and effect.

| Time | Picture and action | Voiceover |
|---|---|---|
| 0–7 s | Two requests for P1 at the same time. Cut to one physical pump. | “Two farmers need the same pump at eight. Who gets the next turn, and how do they know it happened?” |
| 7–20 s | Play a real test call. Show conflict, alternative time and confirmation. | “Ramesh requests water by phone. The service offers the next available slot and records his confirmation.” |
| 20–30 s | Show booking reference and operator selecting the matching demo run. | “The operator checks the booking and sees whether the well has enough water.” |
| 30–47 s | Show 1#, local arming, second 1#, then ten uninterrupted seconds of water and live readings. | “Here on our bench, the operator starts the pump locally. We can see the drive command, current and flow pulses while water reaches the field.” |
| 47–58 s | Show DONE and the saved run. Zoom on elapsed time and pulses. | “The controller stops at the test limit. We record the outcome against the same reference.” |
| 58–69 s | Separate take with low-water input, DRY and zero PWM. | “If the water level is low, the controller refuses to start. That request needs another turn.” |
| 69–80 s | Daylight panel shot or labelled indoor knob. Separate guarded mill clip. | “We also tested a second use for the equipment, a mill motor, and explored how availability changes with sunlight.” |
| 80–90 s | Return to the caller’s status or operator receipt. | “SinchaiSlot connects the promise of a turn with evidence from the pump. The next step is field validation.” |

**Fallback edits:** If calling is outbound, say “The farmer books online and gets a confirmation call.” If status is separate, say “We match the booking to this local run manually.” If there is no receipt page, show B’s recorded summary and call it a test log. If solar is unverified, say “The knob simulates changing sunlight.” Never use a cut to imply the phone remotely started the pump.

**60-second cut:** keep 0–7 problem, 7–19 call, 19–36 physical start and water, 36–46 stop and log, 46–54 dry lockout, 54–60 same reference. Drop solar and mill before shortening the water proof.

## 12 / Rehearsal, submission and judge questions

### Final working session

| Time budget | Software | Hardware |
|---|---|---|
| First 20 min | Verify one call, route, example response and ID. Run replay. | Preserve firmware. Set labels P1, well, field, edge and drive. Test camera angle. |
| Next 40 min | Link ID to USB_A, show fresh vs stale and persist the outcome. | Record one clean run with B summary, physical water and live meter. |
| Next 25 min | Test duplicate calls, occupied slot and interrupted run. | Capture DRY, guard mill and reuse existing separate mill footage. |
| Daylight | Confirm source label and optional schedule response. | Film panel bright/shade comparison without disturbing working wiring. |
| Final hour | Export, verify submission links in private browser and back up. | Review video on a phone with sound off. Check captions, IDs, readability and water visibility. |

### What to save

- Consented call clip or a labelled reenactment, booking screen and matching test ID. Remove personal data and API keys.
- One uncut pump take, one DRY refusal, final B FLOW and DIAG text, A JSONL, daylight or knob footage, and optional separate mill take.
- Repo commit, exact flashed profiles, environment template without secrets, demo instructions and an offline copy of the video. Follow actual submission limits if shorter.

### Answers worth rehearsing

**Can the call start the motor?** “Our current physical start is supervised. The call handles access and scheduling. The edge controller handles the motor and its limits.” Only upgrade that claim once authenticated command delivery is proven.

**Why two boards?** “One handles the local user experience. The second stands in for a drive and monitors the loads. We tested a direct serial connection between them.”

**What if the Internet disappears?** “Local motor protections run on the boards. The laptop can log without Internet. Offline credential verification and automatic backfill are separate milestones.”

**How much water did you save?** “We have physical flow evidence and an enforceable time limit. Field savings require calibrated volume, a baseline and multiple deployments.”

**Why include a mill?** “It shows a second load can use the same bench control path at a different time. We tested the loads separately. Income and field-scale solar surplus are not measured outcomes.”

**Source basis:** Harsh’s bench observations, SinchaiSlot assembly guide pp. 3–4, Hardware Prototype Full Build and Minimum Build pp. 1–5 and 8–9, and the three source snapshots in this kit. Proposed software interfaces are independent of the unreviewed app implementation.
