"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";
import { RetrofitTable } from "@/components/RetrofitTable";
import { Shell } from "@/components/Shell";
import { ErrorNote, Panel, SourceTag } from "@/components/ui";
import { fmt, useApi } from "@/lib/api";
import { type District, type Inputs, unitEconomics } from "@/lib/economics";
import type { Proof } from "@/lib/types";

type Consts = Record<string, { value: number; source?: string }> & { buyer_most_irrigations?: { value: Record<string, number> } };
const CHECKS = [
  ["machine", "People here will bring grain or fodder to the pump"],
  ["near", "The mill and the cutter can stand close to the pump"],
  ["phase", "They have three-phase motors"],
] as const;

export default function RolloutPage() {
  const { data: p, error } = useApi<Proof>("/api/proof");
  const { data: sc } = useApi<{ districts: District[]; years: number[] }>("/api/scale");
  const { data: c } = useApi<Consts>("/api/constants");
  const [name, setName] = useState("Samastipur");
  const [today, setToday] = useState<Inputs["today"]>("own_land");
  const [both, setBoth] = useState(false);
  const [kit, setKit] = useState<number | null>(null);
  const [buyMachines, setBuyMachines] = useState(true);
  const [buyPipe, setBuyPipe] = useState(false);
  const [support, setSupport] = useState(0);
  const [tariff, setTariff] = useState<number | null>(null);
  const [dieselPerHour, setDiesel] = useState<number | null>(null);
  const [demand, setDemand] = useState(1);
  const [millKg, setMillKg] = useState(40);
  const [millRs, setMillRs] = useState(2);
  const [hired, setHired] = useState(false);
  const [checks, setChecks] = useState<Record<string, boolean>>({ machine: true, near: true, phase: true });
  const [power, setPower] = useState(false);
  const [crop, setCrop] = useState("wheat");

  const home = sc?.districts.find((d) => d.name === "Samastipur");
  const d = sc?.districts.find((x) => x.name === name);
  const machines = both && CHECKS.every(([k]) => checks[k]);
  const v = (k: string) => c?.[k]?.value ?? 0;
  const i: Inputs = {
    today, kit: kit ?? Math.round(((both ? p?.money.kit_rs : p?.bom?.first.total_rs) ?? 0) / 1000) * 1000, support,
    machinesRs: buyMachines && machines ? p?.bom?.machines_rs ?? 0 : 0, pipeRs: buyPipe ? p?.bom?.pipe_rs ?? 0 : 0, tariff: tariff ?? v("sinchaislot_tariff_rs_per_m3"),
    dieselPerHour: dieselPerHour ?? v("diesel_water_rs_per_hour"), demand, millKg, millRs, machines, hired,
  };
  const costs = {
    upkeep: v("om_fixed_rs_per_year"), perHour: v("om_rs_per_hour"), helper: v("machine_cost_share"), fee: v("platform_fee_rs_per_month"), hired: v("saur_mitra_revenue_share"),
    co2: v("co2_kg_per_l_diesel"), litresPerHour: v("diesel_l_per_hour_5hp"), dieselFlow: v("diesel_pump_flow_m3h"), loanRate: v("loan_rate"), loanYears: v("loan_years"),
  };
  const r = p && home && d && c ? unitEconomics(p, home, d, i, costs) : null;
  const other = r && p && home && d ? unitEconomics(p, home, d, { ...i, pipeRs: buyPipe ? 0 : p.bom.pipe_rs ?? 0 }, costs) : null;
  const full = p && home && d && demand < 1 ? unitEconomics(p, home, d, { ...i, demand: 1 }, costs) : null;
  const half = p && home && d && power ? unitEconomics(p, home, d, { ...i, demand: demand / 2 }, costs) : null;
  const slow = p && home && d && demand === 1 ? unitEconomics(p, home, d, { ...i, demand: 0.7 }, costs) : null;
  // One watering as farmers here buy it: a layer of water over the field, losses included.
  const acre = (v("buyer_depth_mm") / 1000) * 4046.86;
  const times = c?.buyer_most_irrigations?.value[crop] ?? 1;
  const what = both ? bought(buyMachines && machines, buyPipe) : buyPipe ? "Step one and the pipe are" : "Step one is";
  const served = p ? Math.min(1, p.policies.D.full_service_share.p50) : 0;

  return (
    <Shell title="Will it pay here?">
      <ErrorNote error={error} />
      {p && r && other && d && sc && c && (
        <div className="grid min-w-0 gap-5 xl:grid-cols-[400px_minmax(0,1fr)]">
          <Panel title="The place">
            <div className="flex flex-col gap-5">
              <label className="flex flex-col gap-1.5 text-[14px]">
                District
                <select value={name} onChange={(e) => setName(e.target.value)} className="min-h-11 rounded-lg border border-soil bg-paper px-3 text-[16px]">
                  {sc.districts.map((x) => <option key={x.name} value={x.name}>{x.name}, {x.state}</option>)}
                </select>
                <span className="text-[14px] text-mist">{fmt.n(d.pv_kwh_per_kwp)} kWh from each kWp a year, {fmt.n(d.rain_mm)} mm rain, {sc.years.join(" and ")} <SourceTag kind="real" /></span>
              </label>

              <fieldset>
                <legend className="text-[14px]">What does the solar pump do today?</legend>
                <div className="mt-1.5 grid grid-cols-2 gap-2">
                  <Choice on={today === "own_land"} onClick={() => setToday("own_land")}>Waters the owner&apos;s land</Choice>
                  <Choice on={today === "by_hour"} onClick={() => setToday("by_hour")}>Sells water by the hour</Choice>
                </div>
              </fieldset>

              <Tick on={power} set={setPower}>Many buyers here already have a farm power line</Tick>

              <fieldset>
                <legend className="text-[14px]">Where do you begin?</legend>
                <div className="mt-1.5 grid grid-cols-2 gap-2">
                  <Choice on={!both} onClick={() => { setBoth(false); setKit(null); }}>Step one: our box</Choice>
                  <Choice on={both} onClick={() => { setBoth(true); setKit(null); }}>Both steps at once</Choice>
                </div>
                <p className="mt-2 text-[14px] text-mist">
                  {both ? "The Altivar Solar drive in place of the old controller, with a flour mill and a chaff cutter for the spare sun." : `The controller on the wall stays. Our box beside it books the water, counts it and stops a dry pump. No mill yet. Even before that, a mechanical water meter and a notebook for ${rs(Math.round(p.bom.first.notebook_rs / 1000) * 1000)} keep the same rules.`}
                </p>
              </fieldset>
              <Slider key={both ? "both" : "one"} label={both ? "Cost of the kit" : "Cost of step one"} value={i.kit} set={setKit} min={both ? 100000 : 30000} max={both ? 350000 : 120000} step={both ? 5000 : 1000} show={fmt.rs(i.kit)} note={<>Our <a className="underline underline-offset-2" href={`https://github.com/Prashant-thakur77/SinchaiSlot/blob/main/docs/schneider/${both ? "design-pack.md" : "step-one.md"}`} target="_blank" rel="noreferrer">parts list</a>, with tax. No supplier quote yet.</>} />
              <fieldset>
                <legend className="text-[14px]">What else has to be bought?</legend>
                <div className="mt-1 flex flex-col">
                  {both && <Tick on={buyMachines && machines} set={setBuyMachines} disabled={!machines}>A flour mill and a chaff cutter, {fmt.rs(p.bom.machines_rs)}</Tick>}
                  <Tick on={buyPipe} set={setBuyPipe}>300 m of buried pipe, {fmt.rs(p.bom.pipe_rs)}</Tick>
                </div>
              </fieldset>
              <Slider label="Paid by a grant or subsidy" value={support} set={setSupport} min={0} max={0.9} step={0.05} show={fmt.pct(support)} />
              <Slider label="Water price" value={i.tariff} set={setTariff} min={2} max={6} step={0.1} show={`₹${i.tariff.toFixed(2)} a m³`} note={`Hired diesel water: ₹${r.dieselRs.toFixed(2)} a m³ at ₹${i.dieselPerHour} an hour.`} />
              <Slider label="Diesel pump for hire" value={i.dieselPerHour} set={setDiesel} min={80} max={240} step={10} show={`₹${i.dieselPerHour} an hour`} note={`₹${v("diesel_water_rs_per_hour")} in Chakhaji in 2016 to 2018, ₹${v("diesel_water_rs_per_hour_2021")} across Bihar in 2021-22 (1,440 farmers asked).`} />
              <Slider label="Buyers, against the simulated village" value={demand} set={setDemand} min={0.2} max={1} step={0.05} show={fmt.pct(demand)} note="Slide it down: a new service fills slowly. The figures in Proof are for 100%." />

              {both && <fieldset>
                <legend className="text-[14px]">Can spare sun be used here?</legend>
                <p className="mt-0.5 text-[14px] text-mist">
                  In a GIZ survey only {v("uspc_owners_running_other_machines")} of {v("uspc_owners_surveyed")} owners of a multi-machine controller ran anything but the pump.{" "}
                  <a className="underline underline-offset-2" href={c.uspc_owners_surveyed?.source} target="_blank" rel="noreferrer">Source</a>
                </p>
                <div className="mt-2 flex flex-col gap-1">
                  {CHECKS.map(([key, label]) => (
                    <Tick key={key} on={checks[key]} set={(on) => setChecks({ ...checks, [key]: on })}>{label}</Tick>
                  ))}
                </div>
              </fieldset>}
              {both && <Slider label="Flour brought to the mill" value={millKg} set={setMillKg} min={0} max={85} step={5} show={`${millKg} kg a day`} disabled={!machines} />}
              {both && <Slider label="Price of milling" value={millRs} set={setMillRs} min={1} max={3} step={0.1} show={`₹${millRs.toFixed(2)} a kg`} disabled={!machines} />}
              <fieldset>
                <legend className="text-[14px]">Who runs the pump day to day?</legend>
                <div className="mt-1.5 grid grid-cols-2 gap-2">
                  <Choice on={!hired} onClick={() => setHired(false)}>The owner or group</Choice>
                  <Choice on={hired} onClick={() => setHired(true)}>A hired operator</Choice>
                </div>
              </fieldset>
            </div>
          </Panel>

          <div className="sticky bottom-0 z-10 -mx-4 -my-2 flex items-baseline justify-between border-y border-soil bg-paper px-4 py-3 xl:hidden" aria-hidden>
            <span className="text-[14px] text-mist">{power ? "With a farm line in reach" : `${what} paid back in`}</span><span className="num text-[22px] font-medium">{power ? "do not start here" : paybackText(r.payback)}</span>
          </div>
          <div className="flex min-w-0 flex-col gap-5">
            <Panel>
              <div aria-live="polite">
                {power && <div className="mb-4 border-b border-soil pb-4">
                  <p className="num text-[34px] font-medium leading-tight text-fault md:text-[46px]" data-testid="not-here">Do not start here.</p>
                  <p className="mt-2 max-w-[62ch] text-[16px] leading-relaxed text-fog">Water from an electric pump sold for ₹{v("electric_rent_rs_per_hour_low_2021")} to ₹{v("electric_rent_rs_per_hour_high_2021")} an hour in the same survey, and ours is not cheaper than that. Choose a village without a farm line.{half ? <> If half of the buyers leave for the line, {both ? "the kit" : "step one"} is paid back in <b className="num font-semibold text-ink">{paybackText(half.payback)}</b> and the owner keeps {rs(half.keeps)} a year.</> : null}</p>
                </div>}
                <p className="text-[15px] text-mist">{power ? "Without the farm line it would be otherwise. " : ""}{what} paid back in</p>
                <p className={`num mt-1 font-medium leading-none ${power ? "text-[24px] md:text-[28px] text-mist" : "text-[44px] md:text-[64px]"} ${power ? "" : r.payback === null || r.payback > 7 ? "text-fault" : "text-leaf-ink"}`} data-testid="payback">{paybackText(r.payback)}</p>
                <p className="mt-2 max-w-[62ch] text-[16px] leading-relaxed text-fog" data-testid="buyers">
                  {full ? <>Counted with {fmt.pct(demand)} of the buyers in our simulated village, because a new service fills slowly. With all of them, as in Proof: <b className="num font-semibold text-ink">{paybackText(full.payback)}</b>.</> : <>Counted with every buyer of our simulated village from the first day, as in Proof. A new service fills slowly: with 70% of them it is <b className="num font-semibold text-ink">{slow ? paybackText(slow.payback) : "…"}</b>.</>}
                </p>
                <p className="mt-2 text-[16px] text-fog">{buyPipe ? "Where the buried pipe is already there" : "If the buried pipe has to be laid as well"}: <b className="num font-semibold text-ink">{paybackText(other.payback)}</b>.</p>
                <p className="mt-3 max-w-[62ch] text-[16px] leading-relaxed text-fog">
                  {today === "own_land"
                    ? <>Today the pump earns its owner nothing in cash. With SinchaiSlot the owner keeps {rs(r.keeps)} a year, for {rs(r.cost)} spent.</>
                    : <>{hired ? "A group that sells by the hour and pays an operator" : "An owner who sells by the hour"} keeps about {rs(r.today)} a year. With SinchaiSlot it is {rs(r.keeps)}{r.gain < 0 ? <>, which is <b className="num font-semibold text-fault">{rs(-r.gain)} less</b>. The farmers pay less, and {fmt.pct(served)} of fields are finished instead of {fmt.pct(p.policies.B.full_service_share.p50)}. Raise the water price to see where it comes out level, or stay with selling hours</> : r.gain < 5000 ? ". The gain is small; the farmers gain most" : ""}.</>}
                </p>
                {costs.loanYears > 0 && <p className="mt-2 max-w-[62ch] text-[16px] leading-relaxed text-fog">Bought with a loan of {fmt.pct(costs.loanRate)} over {costs.loanYears} years, {r.afterLoan >= 0 ? <><b className="num font-semibold text-ink">{rs(r.afterLoan)}</b> a year is left while it is paid back.</> : <>the owner has to add <b className="num font-semibold text-fault">{rs(-r.afterLoan)}</b> a year until it is paid back.</>}</p>}
                <p className="mt-2 max-w-[62ch] text-[16px] leading-relaxed text-fog">Farmers around the pump {r.farmersSave >= 0 ? <>save <b className="num font-semibold text-leaf-ink">{rs(r.farmersSave)}</b> a year against hired diesel water.</> : <>would pay {rs(-r.farmersSave)} more than for diesel. Lower the price.</>}</p>
                {both && !machines && <Warn>Without a machine that can be connected, plan on water only.</Warn>}
                {hired && <Warn>A hired operator earns {rs(r.operator)} of this a year, {fmt.pct(v("saur_mitra_revenue_share"))} of all sales.</Warn>}
              </div>
            </Panel>

            <Panel title="Where the money comes from and goes" right={<SourceTag kind="model" />}>
              <Flow total={r.sales} parts={([["Water", r.water, "var(--water)"], ["Flour mill", r.mill, "var(--sun)"], ["Chaff cutter", r.chaff, "var(--chaff)"]] as [string, number, string][]).filter((x) => both || x[0] === "Water")} head={`${rs(r.sales)} comes in`} />
              <dl className="mt-5 grid gap-x-6 gap-y-2 text-[15px] sm:grid-cols-2">
                <Row k="Upkeep of the pump and pipes" v={fmt.rs(r.upkeep)} />
                {hired ? <Row k="Hired operator" v={fmt.rs(r.operator)} /> : both && <Row k="Helper, stones and blades" v={fmt.rs(r.helper)} />}
                <Row k="Our fee" v={fmt.rs(r.fee)} />
                <Row k="The owner keeps" v={rs(r.keeps)} strong />
              </dl>
            </Panel>

            <Panel title="What one farmer saves" right={<SourceTag kind="model" />}>
              <label className="flex flex-wrap items-center gap-3 text-[14px]">
                Crop
                <select value={crop} onChange={(e) => setCrop(e.target.value)} className="min-h-11 rounded-lg border border-soil bg-paper px-3 text-[15px]">
                  {Object.entries(d.crops).map(([id, x]) => <option key={id} value={id}>{x.name}</option>)}
                </select>
              </label>
              <p className="mt-3 max-w-[62ch] text-[16px] leading-relaxed">
                Watering one acre takes about <b className="num">{fmt.n(acre)} m³</b>: <b className="num">{fmt.rs(acre * i.tariff)}</b> from the solar pump, {fmt.rs(acre * r.dieselRs)} from a hired diesel pump.
                {" "}{times === 1 ? "Watered once, as most farmers here buy it" : `Watered ${times} times in a season`}, that is <b className="num">{fmt.rs(acre * (r.dieselRs - i.tariff) * times)}</b> kept per acre.
              </p>
              <p className="mt-2 text-[14px] text-mist">In the simulation {fmt.pct(served)} of requests were finished with solar water in time. In the busiest weeks some farmers still hire diesel.</p>
            </Panel>

            <div className="grid gap-5 md:grid-cols-2">
              <Panel title="Each pump, each year">
                <dl className="grid gap-2 text-[15px]">
                  <Row k="Solar water sold" v={`${fmt.n(r.m3)} m³`} />
                  <Row k="Diesel not burned" v={`${fmt.n(Math.round(r.litres / 10) * 10)} L`} />
                  <Row k="CO₂ not released" v={`${fmt.n(Math.round(r.co2 / 10) * 10)} kg`} />
                </dl>
              </Panel>
              <Panel title="How this is worked out">
                <p className="text-[14px] leading-relaxed text-fog">It starts from the simulated Samastipur pump in <Link href="/lab" className="underline underline-offset-4">Proof</Link> and scales it by this district&apos;s sun and your numbers. It is for choosing a place, not a second simulation. Before a pilot, ask for the block&apos;s groundwater class, the depth of the well and today&apos;s prices.</p>
              </Panel>
            </div>
          </div>
          <div className="min-w-0 xl:col-span-2"><RetrofitTable /></div>
        </div>
      )}
    </Shell>
  );
}

const bought = (machines: boolean, pipe: boolean) => (machines && pipe ? "The kit, both machines and the pipe are" : machines ? "The kit and both machines are" : pipe ? "The kit and the pipe are" : "The kit is");
const rs = (x: number) => fmt.rs(Math.round(x / 100) * 100);
const paybackText = (y: number | null) => (y === null || y > 30 ? "never" : y < 1 ? `${Math.max(1, Math.round(y * 12))} months` : `${y.toFixed(1)} years`);

function Warn({ children }: { children: ReactNode }) {
  return <p className="mt-3 max-w-[68ch] rounded-lg bg-sun/15 px-3 py-2 text-[15px] leading-relaxed text-sun-ink">{children}</p>;
}

function Tick({ on, set, disabled, children }: { on: boolean; set: (on: boolean) => void; disabled?: boolean; children: ReactNode }) {
  return (
    <label className={`flex min-h-11 items-center gap-3 text-[14px] ${disabled ? "opacity-70" : ""}`}>
      <input type="checkbox" checked={on} disabled={disabled} onChange={(e) => set(e.target.checked)} className="h-5 w-5 shrink-0 accent-[var(--leaf-deep)]" />
      <span>{children}</span>
    </label>
  );
}

function Choice({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return <button type="button" aria-pressed={on} onClick={onClick} className={`min-h-11 rounded-full border px-3 text-[14px] leading-tight ${on ? "border-ink bg-ink text-paper" : "border-soil text-fog hover:bg-night-3"}`}>{children}</button>;
}

function Slider({ label, value, set, min, max, step, show, note, disabled }: { label: string; value: number; set: (n: number) => void; min: number; max: number; step: number; show: string; note?: ReactNode; disabled?: boolean }) {
  return (
    <div className={`text-[14px] ${disabled ? "opacity-70" : ""}`}>
      <label className="block">
        <span className="flex items-baseline justify-between gap-3"><span>{label}</span><span className="num font-medium">{show}</span></span>
        <input type="range" aria-label={label} aria-valuetext={show} min={min} max={max} step={step} value={value} disabled={disabled} onChange={(e) => set(Number(e.target.value))} className="mt-1.5 h-6 w-full accent-[var(--leaf-deep)]" />
      </label>
      {note && <p className="text-[14px] text-mist">{note}</p>}
    </div>
  );
}

function Row({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return <div className={`flex items-baseline justify-between gap-4 border-b border-soil pb-1.5 ${strong ? "font-semibold" : ""}`}><dt className={strong ? "" : "text-fog"}>{k}</dt><dd className="num whitespace-nowrap">{v}</dd></div>;
}

function Flow({ total, parts, head }: { total: number; parts: [string, number, string][]; head: string }) {
  return (
    <div>
      <p className="num text-[20px] font-medium">{head}</p>
      <div className="mt-2 flex h-9 w-full gap-[2px] overflow-hidden rounded-full" role="img" aria-label={parts.map(([n, v]) => `${n} ${fmt.rs(v)}`).join(", ")}>
        {parts.filter((x) => x[1] > 0).map(([n, v, col]) => <div key={n} style={{ width: `${(v / total) * 100}%`, background: col }} className="transition-[width] duration-300 motion-reduce:transition-none" />)}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[14px]">
        {parts.map(([n, v, col]) => <li key={n} className="flex items-center gap-2"><span className="h-3 w-3 rounded-full" style={{ background: col }} aria-hidden />{n} <span className="num text-mist">{fmt.rs(v)}</span></li>)}
      </ul>
    </div>
  );
}
