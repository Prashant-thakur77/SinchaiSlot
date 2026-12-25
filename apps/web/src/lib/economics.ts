import type { Proof } from "./types";

export type District = {
  name: string; state: string; lat: number; lon: number; elevation_m: number;
  pv_kwh_per_kwp: number; pump_m3_per_year_if_always_on: number; pv_kwh_per_kwp_by_month: number[]; rain_mm: number;
  crops: Record<string, { name: string; irrigations: number; gross_m3_per_acre: number }>;
};
export type Costs = { upkeep: number; perHour: number; helper: number; fee: number; hired: number; co2: number; litresPerHour: number; dieselFlow: number; loanRate: number; loanYears: number };
export type Inputs = {
  today: "own_land" | "by_hour"; kit: number; machinesRs: number; pipeRs: number; support: number; tariff: number; dieselPerHour: number;
  demand: number; millKg: number; millRs: number; machines: boolean; hired: boolean;
};
export type Result = {
  water: number; mill: number; chaff: number; sales: number; upkeep: number; helper: number; operator: number; fee: number;
  keeps: number; today: number; gain: number; cost: number; payback: number | null; afterLoan: number; m3: number; dieselRs: number; farmersSave: number; litres: number; co2: number;
};

/** Straight line through the simulated points, flat beyond the last one. */
function curve(points: [number, number][], x: number): number {
  for (let i = 1; i < points.length; i++) {
    const [x0, y0] = points[i - 1], [x1, y1] = points[i];
    if (x <= x1) return y0 + ((x - x0) / (x1 - x0)) * (y1 - y0);
  }
  return points[points.length - 1][1];
}

/** Flour ground in a year for the grain that comes to the mill each day, from the runs of the yearly comparison. */
function flour(p: Proof, kgPerDay: number): number {
  const at = (kg: number, rs: number): [number, number] => [kg, rs / MILL_RS];
  const swept = p.sweeps.grain.map((r) => at(Number.parseInt(r.point), r.revenue_mill_rs));
  const base = p.sweeps.base.find((r) => r.policy === "D")!;
  return curve([[0, 0], ...[...swept, at(BASE_KG, base.revenue_mill_rs)].sort((a, b) => a[0] - b[0])] as [number, number][], kgPerDay);
}
/** The part of the water that is still sold when only a part of the buyers comes. Those who come get more of the sun, so it falls
 *  more slowly than the buyers do: with half of them it is more than half. From the runs of the yearly comparison. */
function sold(p: Proof, buyers: number): number {
  const all = p.sweeps.base.find((r) => r.policy === "D")!.diesel_l_avoided; // litres follow the water sold
  const at = (r: { diesel_l_avoided: number }, share: number): [number, number] => [share, r.diesel_l_avoided / all];
  const gone = p.sweeps.buyers_lost_to_the_grid.filter((r) => r.policy === "D").map((r) => at(r, 1 - Number.parseInt(r.point) / 100));
  const coming = (p.sweeps.slow_start ?? []).filter((r) => r.point.startsWith("70%")).map((r) => at(r, 0.7));
  return curve([[0, 0], ...[...gone, ...coming, [1, 1] as [number, number]].sort((a, b) => a[0] - b[0])] as [number, number][], buyers);
}
const MILL_RS = 2, BASE_KG = 40; // the price and the grain the published runs were made with (constants.yaml)

const hoursAt = (D: Proof["policies"][string], share: number) => D.pump_h.p50 * ((D.owner_m3.p50 + D.buyers_solar_m3.p50 * share) / (D.owner_m3.p50 + D.buyers_solar_m3.p50));

/** The cash of the middle village is not exactly the sum of its middle parts (a few hundred rupees apart). The difference is carried
 *  in the upkeep, so that the published inputs give the published cash: with all, 70% and half of the buyers, and with an operator. */
function middle(p: Proof, k: Costs, withMachines: boolean, hired: boolean, buyers: number): number {
  const D = p.policies[withMachines ? "D" : "D-water-only"], machines = withMachines ? flour(p, BASE_KG) * MILL_RS + D.revenue_chaff_rs.p50 : 0;
  const parts = (share: number) => {
    const water = D.revenue_water_rs.p50 * share, wages = hired ? (water + machines) * k.hired : machines * k.helper;
    return water + machines - wages - k.upkeep - k.perHour * hoursAt(D, share) - 12 * k.fee;
  };
  const all = D[hired ? "hired_operator_cash_rs" : "owner_cash_rs"].p50 - parts(1);
  const fewer = withMachines ? [] : (p.money.slow_start ?? []).map((r): [number, number] => {
    const come = r.buyers.startsWith("every") ? 1 : r.buyers.startsWith("half") ? 0.5 : Number.parseInt(r.buyers) / 100;
    return [come, (hired ? r.hired_cash_rs : r.owner_cash_rs) - parts(sold(p, come))];
  }).sort((a, b) => a[0] - b[0]);
  if (fewer.length < 2) return all;
  return curve([[0, fewer[0][1]], ...fewer], buyers);
}

/** One pump, one year. Starts from the middle simulated Samastipur village and scales it by the district's sun and the
 *  visitor's numbers. An estimate for choosing a place, not another simulation. */
export function unitEconomics(p: Proof, home: District, d: District, i: Inputs, k: Costs): Result {
  const D = p.policies.D;
  const sunWater = Math.min(1, d.pump_m3_per_year_if_always_on / home.pump_m3_per_year_if_always_on);
  const sunMachines = Math.min(1, d.pv_kwh_per_kwp / home.pv_kwh_per_kwp);
  const share = sold(p, i.demand);
  const m3 = D.buyers_solar_m3.p50 * sunWater * share;
  const water = m3 * i.tariff;
  const mill = i.machines ? sunMachines * flour(p, i.millKg) * i.millRs : 0;
  const chaff = i.machines ? sunMachines * D.revenue_chaff_rs.p50 : 0;
  const sales = water + mill + chaff;
  const upkeep = k.upkeep + k.perHour * hoursAt(D, share) - middle(p, k, i.machines, i.hired, i.demand);
  const operator = i.hired ? sales * k.hired : 0;
  const helper = i.hired ? 0 : (mill + chaff) * k.helper; // a hired operator also runs the machines
  const fee = 12 * k.fee;
  const keeps = sales - upkeep - operator - helper - fee;
  const today = i.today === "by_hour" ? (i.hired ? p.policies.B.hired_operator_cash_rs.p50 : p.money.hourly_seller_cash_rs) : 0; // like with like
  const gain = keeps - today;
  const cost = (i.kit + i.machinesRs + i.pipeRs) * (1 - i.support);
  const loan = k.loanYears ? (cost * k.loanRate) / (1 - (1 + k.loanRate) ** -k.loanYears) : 0;
  const dieselRs = i.dieselPerHour / k.dieselFlow;
  const litres = (m3 / k.dieselFlow) * k.litresPerHour; // only the fields that buy water, as in the yearly comparison
  return {
    water, mill, chaff, sales, upkeep, helper, operator, fee, keeps, today, gain, cost, payback: gain > 500 ? cost / gain : null, afterLoan: keeps - loan,
    m3, dieselRs, farmersSave: m3 * (dieselRs - i.tariff), litres, co2: litres * k.co2,
  };
}
