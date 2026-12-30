/** What /api/bench says about the real small pump (services/api/sinchai_api/bench.py). */
export type BenchRun = {
  phase: "sent" | "locked" | "waiting" | "starting" | "running" | "over";
  booking_id: string; test: boolean; farmer: string | null; ask_code: boolean; wrong_code: boolean;
  start: string; end: string; left_s: number; total_s: number; slot: [string, string] | null; today_m3: number | null;
  started: string | null; stopped: string | null; ran_s: number; litres: number | null;
  why: string | null; done: boolean; note: string | null;
  receipt: { receipt_id: string; m3: number; amount_rs: number; start: string; end: string; hash: string } | null;
};
export type Bench = {
  on: boolean; usb: boolean; broker: boolean; online: boolean; now: string; board: "esp32" | "simulated" | null; drive: boolean;
  stopped: boolean; stopped_why: string | null; log: { at: string; text: string }[]; run: BenchRun | null;
  reading: { float_water: boolean | null; float_fitted: boolean | null; flow_fitted: boolean | null; ma: number | null; mv: number | null; ml_min: number | null; pwm_pct: number | null; sun_pct: number | null; rssi: number | null } | null;
};

export const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
export const waterText = (litres: number | null) => (litres == null ? "–" : `${litres.toFixed(2)} litres`);

/** One sentence for the whole state, the most urgent thing first. */
export function headline(b: Bench | null): string {
  if (!b) return "Looking for the pump…";
  const r = b.run;
  if (!b.online) return r?.phase === "running" ? "No news from the controller. It stops the pump on time by itself." : "The controller is not connected";
  if (b.stopped) return `Stopped: ${b.stopped_why}`;
  if (!b.drive) return "The controller does not hear the drive";
  if (!r) return "Pump off. Pick a booking below";
  switch (r.phase) {
    case "sent": return "Sending the time to the pump…";
    case "locked": return "Locked: waiting for the farmer's code";
    case "waiting": return "Ready. The pump starts by itself";
    case "starting": return "Starting the pump…";
    case "running": return "The pump is running";
    case "over": return r.done ? "Done. The pump stopped by itself" : `Over: ${r.why}`;
  }
}

export const tone = (b: Bench | null) =>
  b?.stopped ? "border-fault/60 bg-fault/10" : b?.run?.phase === "running" ? "border-water bg-water/25" : "border-soil bg-night-2";

/** What /api/bench/usb says: Harsh's boards, only listened to (services/api/sinchai_api/bench_usb.py). */
export type UsbReceipt = {
  booking_ref: string; run_id: string; source: string; started_at_utc: string | null; ended_at_utc: string | null; duration_ms: number; stop_reason: string | null;
  pulse_delta: number | null; litres: null; min_mV: number | null; max_mV: number | null; peak_abs_mA: number | null; figures_from: string; water_observed: boolean;
  solar_source: string; sync_status: string; evidence_file: string | null; note: string | null;
  outcome: "ran" | "dry" | "stopped" | "review" | "not_started"; to_check: string[]; missing: string[];
};
export type Usb = {
  on: boolean; source: "USB_A" | "REPLAY"; port: string | null; error: string | null; fresh: boolean; last_seen_s: number | null; why: string | null;
  sample: { state: string; float_raw: number; knob_pct: number; bus_mV: number; current_mA: number; pwm_pct: number; pulses_total: number; booking_ref: string | null } | null;
  chart: [number, number, boolean][]; log: { at: string; text: string }[]; dry: boolean; sample_log: string | null;
  run: {
    run_id: string; booking_id: string; farmer: string; slot: [string, string]; source: string; phase: "linked" | "running" | "ended" | "closed";
    started: string | null; ended: string | null; seconds: number; pulses: number | null; reason: string | null; why: string | null;
    min_mV: number | null; max_mV: number | null; peak_mA: number | null; odd: string[]; receipt: UsbReceipt | null;
  } | null;
};

/** The words of board B, for people. The word itself stays beside it, because it is what the display on the table shows. */
const STATE: Record<string, string> = {
  LOCKED: "Locked. Nothing is chosen", PUMP_LOCKED: "Pump chosen, not armed", PUMP_ARMED: "Armed. 1 and # start the pump", PUMP_RUN: "The pump is running",
  MILL_LOCKED: "Mill chosen, not armed", MILL_ARMED: "Mill armed", MILL_RUN: "The mill is running", DONE: "The ten seconds are over", STOPPED: "Stopped by hand",
  DRY: "The water is too low, so the pump stays off", NO_FLOW: "Stopped: no water in the hose", WAIT_STOP: "Resting for three seconds", EXPIRED: "Armed too long. Choose again",
  CHECK_LINK_POWER: "Not armed: check power and cable", CHECK_POWER: "Not started: check the power", LINK_LOST: "Stopped: the cable between the boards", CURRENT: "Stopped: too much current",
  UNDERVOLTAGE: "Stopped: voltage too low", OVERVOLTAGE: "Stopped: voltage too high", INA_ERROR: "The current sensor does not answer", PWM_ERROR: "The pump output failed",
  SELECT_PUMP: "Choose the pump first: 1 and #", SELECT_MILL: "Choose the mill first: 2 and #", RESELECT: "Choose again", MILL_DISABLED: "This sketch runs the pump only", PUMP_DISABLED: "This sketch runs the mill only",
};
export const stateText = (s: string) => STATE[s] ?? s;
export const OUTCOME = {
  ran: "Watered", dry: "Not watered: the water is too low", stopped: "Not completed", review: "To be checked", not_started: "The pump did not run",
} as const;
