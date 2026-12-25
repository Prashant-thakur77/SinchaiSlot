#pragma once
// Site configuration. Secrets are provisioned into NVS at install time, not compiled in.
#ifndef SINCHAI_PUMP_ID
#define SINCHAI_PUMP_ID "P1"
#endif
#define MODBUS_BAUD 19200          // NVE41308 p.32: factory 19.2 kbps
#define MODBUS_CONFIG SERIAL_8E1   // NVE41308 p.33: factory 8E1
#define DRIVE_ADDR 1               // ADD (6001) must be set 1..247 on the drive (factory OFF)
#ifndef CONTROL_PERIOD_MS
#define CONTROL_PERIOD_MS 2000
#endif
#ifndef SINCHAI_TIME_SCALE
#define SINCHAI_TIME_SCALE 1       // simulated seconds per real second; 1 on a real board
#endif
#ifndef BUSY_PERIOD_MS
#define BUSY_PERIOD_MS 100         // while a motor is being started or changed the loop looks this often
#endif
#ifndef CHECKPOINT_MS
#define CHECKPOINT_MS 60000        // the meter goes to flash every minute while a machine runs
#endif
#define DRY_RUN_PERSIST_S 20       // same as sinchai_jal.budget.DryRunGuard
#define MQTT_BUFFER 8192
#define WATCHDOG_S 30              // a loop that hangs this long restarts the board, which drops every coil

// Same values as sinchai_edge.controller
#define RETRY_START_S 30           // a pump that did not start, or stopped by itself, is started again
#define MILL_LOW_KW 2.0f           // in weaker sun a stone mill grinds badly and a cutter jams, so they are stopped
#define CHAFF_LOW_KW 0.6f
#define LOW_S 180
#define PUMP_LOW_HZ 30.0f          // below this the pump motor's bearing has no film of water and the motor little cooling (Grundfos MS6000 p.11, p.12)
#define PUMP_REST_S 600            // after LOW_S below it, or a start that the sun did not carry for as long: then it is tried again
#define READY_S 120                // a press of the ready button counts for this long, and for one run: whoever pressed is still there
#define HORN_S 5                   // everybody near the machine hears this before anything moves
#define PRESS_MS 50                // a shorter pulse on the button's wire is a disturbance, not a hand. Real milliseconds
#define KEY_WAIT_MS 30000          // a code that is not finished is forgotten after this long
#define METER_SILENT_S 180         // the pump runs and the water meter gives no pulse for this long: the drive's estimate takes over
#define METER_DIFFERS 0.2f         // more than this between meter and drive over one run is reported
#define PULSE_MS 50                // the water meter's contact has to rest this long before it counts again. Real milliseconds
#define MILL_RATED_KW 3.7f         // same as sinchai_devices.adapter.MOTOR_KW; the pump's is in pump_curve.h
#define CHAFF_RATED_KW 1.5f
#define OLD_IDLE_KW 0.05f          // another maker's controller that takes less than this does not run its pump
#define OLD_DRY_S 300              // it takes power and no water comes for this long, in a sun too weak to say why: the pump rests,
#define OLD_DRY_RESTS 3            // and at the third rest in a row without a drop between them it is taken for a dry well
#define OLD_IDLE_S 600             // told to run, and taking nothing for this long: somebody should look at its display
#define OLD_RUNS_ON_S 60           // told to stop, and still taking power after this long: a relay that sticks, or an input that works the
                                   // wrong way round
#define LOAD_LEFT_KWH 0.01f        // a machine with less than this left for the day is not started

// Same values as sinchai_devices.charger, in seconds
#define CHARGER_SPARE_S 300        // so long the sun has to be more than the drive can use before the charger goes on
#define CHARGER_LEAST_S 600        // and then it stays as it is for at least this long, on or off,
#define CHARGER_LOW_S 60           // unless the drive really gets too little: below CHARGER_LOW_HZ for this long
#define CHARGER_LOW_HZ 45.0f
#define CHARGER_GONE_S 60          // after that it goes off when there was no spare sun for this long

// Same values as sinchai_devices.changeover, in seconds
#define STOP_TIMEOUT_S 30.0f
#define STILL_A 0.5f               // LCR below this: no current through the motor. At 0 Hz the drive may still send its braking current (ADC)
#define OPEN_TIMEOUT_S 1.0f        // the Python edge looks at the opened contactor one step (1 s) later
#define SELECT_TIMEOUT_S 2.0f
#define CLOSE_TIMEOUT_S 0.15f      // after this the feedback contact is asked for the last time
#define SPEED_TIMEOUT_S 30.0f      // in weak sun a motor may never reach 45 Hz; the changeover ends anyway

// How long the drive may take to answer. Real milliseconds in every build: this is the cable, not the machine.
#define START_TIMEOUT_MS 3000
// The drive stops the motor by itself after 5 s without a request, but every request resets that timer, also one whose
// answer never arrives. So a board that hears nothing has to be silent itself. Same values as sinchai_edge.controller.
#define DEAF_MS 10000              // without a valid answer for this long: one last stop, then silence
#define RAMP_DOWN_MS 20000         // the drive's 5 s, its ramp (DEC, checked before the start: at most 10 s) and 5 s more; then the contactors open
#define LISTEN_EVERY_MS 30000      // one question now and then, to see whether the drive is back

// Pins (README.md has the wiring). None of them is a strapping or flash pin, and none of the outputs
// moves while the chip boots. The RS-485 pins are named here because the framework's own choice for Serial2 has
// changed between versions (now 4 and 25, which are the driver enable and the coil of K1 on this board).
#if CONFIG_IDF_TARGET_ESP32S3
// ESP32-S3: 26-32 belong to its flash, 33-37 to its memory on some modules, 19 and 20 to USB, 43 and 44 to the serial port.
#define PIN_RS485_RX 16
#define PIN_RS485_TX 17
#define PIN_COIL_K1 5
#define PIN_COIL_K2 6
#define PIN_COIL_K3 7
#define PIN_AUX_K1 8
#define PIN_AUX_K2 9
#define PIN_AUX_K3 10
#define PIN_CHARGER_EN 11
#define PIN_READY 12
#define PIN_HORN 13
#define PIN_FLOW 14
#define PIN_SDA 18
#define PIN_SCL 21
#define UART_PINS 43, 44
#else
#define PIN_RS485_RX 16
#define PIN_RS485_TX 17
#define PIN_COIL_K1 25             // pump            HIGH = coil on
#define PIN_COIL_K2 26             // flour mill
#define PIN_COIL_K3 27             // chaff cutter
#define PIN_AUX_K1 18              // normally-closed contact, 24 V through an optocoupler that pulls to GND, pull-up on:
#define PIN_AUX_K2 19              //   LOW = contactor open; HIGH = contactor closed, or a broken wire
#define PIN_AUX_K3 21
#define PIN_CHARGER_EN 33          // HIGH = the battery charger may run
#define PIN_READY 13               // ready button at the mill and the cutter, the same way: LOW = pressed
#define PIN_HORN 32                // HIGH = horn
#define PIN_FLOW 34                // water meter's pulse contact, to GND; this pin needs an outside 10 k pull-up
#define PIN_SDA 23                 // clock chip and keypad
#define PIN_SCL 22
#define UART_PINS 1, 3             // USB serial
#endif

#define PIN_STOP PIN_AUX_K2        // beside another maker's controller there is no K2: the red button's second contact, wired the same
                                   // way: LOW = the button is out; HIGH = pressed, or a broken wire

// Verified Altivar ATV320 registers (docs/schneider/register_map.yaml)
#define REG_CMD 8501
#define REG_LFR 8502
#define REG_ETA 3201
#define REG_RFR 3202
#define REG_LCR 3204
#define REG_THD 3209
#define REG_OPR 3211
#define REG_APH 3230
#define REG_UNT 3234
#define REG_HMIS 3240              // what the drive shows on its display
#define REG_LFT 7121
#define REG_CNFS 8020              // active motor configuration: 0 = changing, 1..3 = configuration 0..2
#define REG_TTO 6005               // Modbus timeout, 0.1 s
#define REG_SLL 7010               // what the drive does when this board goes silent

#define ETA_FAULT 0x0008           // status word: the drive is in fault
#define HMIS_STO 30                // Safe Torque Off: the emergency stop is pressed
#define LFT_NO_SUN 22              // USF, undervoltage: every evening the panels give too little for the drive. It clears by itself
                                   // (PKR47019 p.122, p.160)
#define COMM_TIMEOUT_DS 50         // 5 s
#define SLL_PER_STT 2              // stop on the ramp, no fault (NVE41308 p.66); the factory value trips SLF1

#define CMD_SHUTDOWN 0x0006
#define CMD_SWITCH_ON 0x0007
#define CMD_ENABLE_OP 0x000F
#define CMD_FAULT_RESET 0x0080
#define CMD_CONFIG_1 (1 << 12)     // C112, assigned to CNF1: flour mill (NVE41295 p.292)
#define CMD_CONFIG_2 (1 << 13)     // C113, assigned to CNF2: chaff cutter

// Two uses on one pin would let serial data switch a contactor, so the build stops.
constexpr int USED_PINS[] = {UART_PINS, RS485_DE_PIN, PIN_RS485_RX, PIN_RS485_TX, PIN_COIL_K1, PIN_COIL_K2, PIN_COIL_K3,
                             PIN_AUX_K1, PIN_AUX_K2, PIN_AUX_K3, PIN_CHARGER_EN, PIN_READY, PIN_HORN,
                             PIN_FLOW, PIN_SDA, PIN_SCL,
#ifdef SINCHAI_4G
                             MODEM_TX_PIN, MODEM_RX_PIN,
#endif
};
constexpr bool pinsDiffer() {
  for (unsigned i = 0; i < sizeof(USED_PINS) / sizeof(int); i++)
    for (unsigned j = 0; j < i; j++)
      if (USED_PINS[i] == USED_PINS[j]) return false;
  return true;
}
static_assert(pinsDiffer(), "two uses on one pin");
