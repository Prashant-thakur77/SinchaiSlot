export type Band = { p10: number; p50: number; p90: number; n: number };
export type PolicyBands = Record<string, Band>;
export type Gain = Band & { better_in: number };
/** One line of a sweep: what one assumption, changed, does to one way of running the pump. */
export type SweepRow = { point: string; policy: string; full_service_share: number; solar_share_used: number; owner_cash_rs: number; revenue_mill_rs: number; diesel_l_avoided: number; buyers_solar_m3?: number } & Record<string, number | string>;
export type Tariff = { tariff: number; cheaper_than_diesel: number; cheaper_than_hourly_solar: number; owner_cash_rs: number; vs_hourly_seller_rs: number; everything_paid_back_years: number };
/** Step one while only a part of the buyers has come; null years: never paid back. */
export type SlowStart = { buyers: string; owner_cash_rs: number; owner_years: number | null; hired_cash_rs: number; hired_years: number | null };
/** What an owner has to buy, and in how many years the pump earns it back. */
export type Payback = { key: string; what: string; rs: number; cash_rs: number; years: number | null; after_loan_rs: number };
/** One pump by the land it waters: the share of fields each way of selling finishes there. */
export type SizeRow = { pump: string | number; ha: number; families: number; finished: Record<string, number>; step_one_cash_rs: number; both_steps_cash_rs: number };

export type Proof = {
  generated_at: string;
  labels: Record<string, string>;
  setup: { villages: number; real_pumps: number; years: number[]; households: number; area_ha: number; pv_kwp: number; runs_per_policy: number; policies: string[] };
  field_check: {
    label: string;
    fitted: { share_of_irrigations_bought_here: number };
    pumps: { pump: number; logged_h: number; simulated_h: number }[];
    predicted: { correlation_of_hours_across_pumps: number; mean_error_per_pump: number; worst_error_per_pump: number; revenue_rs_mean: number; revenue_rs_field_mean: number };
  };
  forecast: {
    sinchaislot_meta: { pinball_w_m2: number; p10_p90_coverage: number; mae_p50_w_m2: number };
    persistence: { pinball_w_m2: number; p10_p90_coverage: number; mae_p50_w_m2: number };
    climatology: { pinball_w_m2: number; p10_p90_coverage: number };
    base_icon_seamless: { pinball_w_m2: number };
    skill_vs_persistence: number;
    skill_vs_climatology: number;
    n_test_hours: number;
    train_years: number[];
    test_years: number[];
    [k: string]: unknown;
  };
  policies: Record<string, PolicyBands>;
  gains: Record<string, Gain>;
  money: {
    kit_rs: number;
    payback: Payback[];
    slow_start: SlowStart[];
    tariffs: Tariff[];
    tariff_that_equals_hourly_selling: number;
    choices?: { key: string; what: string; price_rs_per_m3: number; kit_rs: number; finished: number; owner_cash_rs: number; group_cash_rs: number; farmers_save_rs: number }[];
    hourly_seller_cash_rs: number;
    no_machine_owner_cash_rs: number;
    diesel: { flow_m3h: number; rs_per_hour: number; rs_per_m3: number; cheaper: number; litres_avoided: number }[];
    mill_price: { rs_per_kg: number; owner_cash_rs: number }[];
  };
  bom: { total_rs: number; machines_rs: number; pipe_rs: number; everything_rs: number; first: { total_rs: number; notebook_rs: number; stays_rs: number } };
  by_size: SizeRow[];
  sweeps: Record<string, SweepRow[]>;
  what_if: { group: string; point: string; owner_cash_rs: number; full_service_share?: number; solar_share_used?: number }[];
  demo_day: {
    date: string;
    slots: string[];
    pv_actual_kw: number[];
    pv_q10_kw: number[];
    pv_q50_kw: number[];
    pv_q90_kw: number[];
  };
  weekly_example: Record<string, { week: string[]; pv_kwh: number[]; useful_kwh: number[]; pump_kwh: number[] }>;
  headline: Record<string, number>;
  limits: string[];
};

export type Slot = {
  slot: number;
  start: string;
  action: "req" | "mill" | "chaff" | "battery" | "idle";
  booking_id: string | null;
  farmer: string | null;
  tenant: boolean | null;
  water_m3: { P10: number; P50: number; P90: number };
  mill_kwh: number;
  chaff_kwh: number;
  battery_kwh: number;
};

export type Change = {
  kind: string;
  subject: string;
  household: string | null;
  old_slots: string[];
  new_slots: string[];
  reason_en: string;
  reason_hi: string;
  old_m3?: number;
  new_m3?: number;
  rest_m3?: number;
};

export type Snapshot = {
  day: string;
  /** 1 on the demo day with its cloud, then the days that follow it. */
  day_no?: number;
  of_days?: number;
  next_day?: string | null;
  server_since?: string;
  clock: string;
  plan_version: number;
  cloud_applied: boolean;
  cloud_at?: string | null;
  slots: Slot[];
  forecast: { labels: string[]; q10: number[]; q50: number[]; q90: number[]; actual: number[]; nowcast: number[] };
  summary: { water_m3_p50: number; water_m3_p10: number; mill_kwh_p50: number; chaff_kwh_p50: number; battery_kwh_p50: number; pv_kwh_p50: number };
  diffs: { version: number; at: string; reason: string; changes: Change[] }[];
  callbacks: { at: string; farmer_id: string; name: string; language: string; text: string; text_en?: string | null; change: Change }[];
  budget: { annual_m3: number; remaining_m3: number; used_m3: Record<string, number> };
  edge: { pump_id: string; plan_version: number; active: string | null; tripped: string | null; budget_left_m3: number; outbox: number; uplink: boolean; run: { booking_id: string | null; start: string; m3: number; kwh: number } | null } | null;
  playing: boolean;
};

export type Telemetry = {
  ts: string;
  state: string;
  eta: number;
  hmis: number;
  freq_hz: number;
  speed_rpm: number;
  current_a: number;
  power_pct: number;
  power_kw: number;
  motor_v: number;
  thermal_pct: number;
  energy_kwh: number;
  run_hours: number;
  fault: string | null;
  fault_lft: number;
  fault_name: string | null;
  source: string;
  pv_kw?: number;
  pv_kw_available?: number;
  flow_m3h_true?: number;
  low_light?: boolean;
  active_booking?: string | null;
};

export type LedgerRow = {
  seq: number;
  receipt_id: string;
  kind: string;
  booking_id: string | null;
  pump_id: string;
  plot_id: string | null;
  farmer_ref: string | null;
  tenant: boolean | null;
  start: string;
  end: string;
  kwh: number;
  m3: number;
  amount_rs: number;
  diesel_l_avoided: number;
  co2_kg_avoided: number;
  method: string;
  m3_drive?: number | null;
  hash: string;
  prev_hash: string;
};

export type ToolCall = { tool: string; args: Record<string, unknown>; result: Record<string, unknown>; needs_confirmation: boolean; confirmed: boolean | null; error: string | null; latency_ms: number };

export type AgentReply = {
  run_id: string;
  reply: string;
  tool_calls: ToolCall[];
  latency_ms: number;
  provider: string;
  language: string;
  pending?: { tool: string; args: Record<string, unknown> } | null;
  intent?: string;
  closed?: boolean;
  session_id?: string;
};
