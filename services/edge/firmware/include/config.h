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
#define RETRY_START_S 30           // a drive that did not start, or stopped by itself, is started again
#define MILL_MIN_KW 2.0f           // below this a stone mill grinds badly, so it is stopped
#define MILL_LOW_S 180
#define MILL_RATED_KW 3.7f         // same as sinchai_devices.adapter.MOTOR_KW; the pump's is in pump_curve.h
#define CHAFF_RATED_KW 1.5f
#define LOAD_LEFT_KWH 0.01f        // a machine with less than this left for the day is not started

// Same values as sinchai_devices.changeover, in seconds
#define STOP_TIMEOUT_S 30.0f
#define OPEN_TIMEOUT_S 1.0f        // the Python edge looks at the opened contactor one step (1 s) later
#define SELECT_TIMEOUT_S 2.0f
#define CLOSE_TIMEOUT_S 0.15f      // DBS factory setting
#define SPEED_TIMEOUT_S 30.0f      // in weak sun a motor may never reach 45 Hz; the changeover ends anyway

// How long the drive may take to answer. Real milliseconds in every build: this is the cable, not the machine.
#define START_TIMEOUT_MS 3000
#define DRIVE_SILENT_MS 30000

// Pins (README.md has the wiring). None of them is a strapping, flash or input-only pin, and none of the outputs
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
#define UART_PINS 43, 44
#else
#define PIN_RS485_RX 16
#define PIN_RS485_TX 17
#define PIN_COIL_K1 25             // pump            HIGH = coil on
#define PIN_COIL_K2 26             // flour mill
#define PIN_COIL_K3 27             // chaff cutter
#define PIN_AUX_K1 18              // normally-closed mirror contact to GND, pull-up on:
#define PIN_AUX_K2 19              //   LOW = contactor open; HIGH = contactor closed, or a broken wire
#define PIN_AUX_K3 21
#define PIN_CHARGER_EN 33          // HIGH = the battery charger may run
#define UART_PINS 1, 3             // USB serial
#endif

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
#define REG_LFT 7121
#define REG_CNFS 8020              // active motor configuration: 0 = changing, 1..3 = configuration 0..2
#define REG_TTO 6005               // Modbus timeout, 0.1 s
#define REG_SLL 7010               // what the drive does when this board goes silent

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
                             PIN_AUX_K1, PIN_AUX_K2, PIN_AUX_K3, PIN_CHARGER_EN};
constexpr bool pinsDiffer() {
  for (unsigned i = 0; i < sizeof(USED_PINS) / sizeof(int); i++)
    for (unsigned j = 0; j < i; j++)
      if (USED_PINS[i] == USED_PINS[j]) return false;
  return true;
}
static_assert(pinsDiffer(), "two uses on one pin");
