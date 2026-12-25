"use client";

import Link from "next/link";
import { Shell } from "@/components/Shell";
import { ErrorNote, Panel, SourceTag, Stat } from "@/components/ui";
import { API, fmt, useApi } from "@/lib/api";
import { longDate, shortDate } from "@/lib/day";
import { faultInWords } from "@/lib/faults";
import { oneName } from "@/lib/words";

type Passport = {
  pump: { pump_id: string; name: string; kwp: number; operator: string };
  as_of: string; period_days: number; receipts: number; days_with_receipts: number;
  utilisation_kwh_per_kwp_yr: number; energy_kwh: number; water_m3: number; farmers_served: number;
  tenant_water_share: number | null; revenue_rs: number; revenue_by_kind_rs: Record<string, number>;
  monthly_revenue_rs: Record<string, number>; monthly_by_kind_rs: Record<string, Record<string, number>>; uptime: number | null; faults: { code: string; count: number }[];
  fault_log: { code: string; at: string; downtime_h: number }[]; downtime_h: number;
  repayment_on_time: number | null; after_harvest_credits: number; ledger_verified: boolean; data_health: string;
  score: { value: number; grade: string; weights: Record<string, number>; parts: Record<string, number>; note: string };
  water_quality: { ec_dsm: number; tds_mg_l: number; label_en: string; restriction: string };
};

const KIND: Record<string, { label: string; cls: string }> = {
  water: { label: "Water", cls: "bg-water" }, mill: { label: "Flour mill", cls: "bg-sun" },
  chaff: { label: "Chaff cutter", cls: "bg-chaff" }, battery: { label: "Battery packs", cls: "bg-mist" },
};
const PART_LABEL: Record<string, string> = {
  utilisation: "Sun put to work", uptime: "Time ready to run", repayment: "Credit paid back on time",
  revenue_stability: "Income even from month to month", data: "Receipts untouched and pump reporting",
};

const monthName = (m: string) => new Date(`${m}-15T12:00:00`).toLocaleDateString("en-GB", { month: "long" });

function ScoreBar({ value, grade }: { value: number; grade: string }) {
  return (
    <div className="w-full" role="img" aria-label={`Scorecard ${value} of 100, grade ${grade}`}>
      <div className="flex items-baseline justify-between">
        <span className="num text-7xl leading-none text-ink">{value}<span className="ml-1 text-base text-mist">/ 100</span></span>
        <span className="stamp-in num rotate-[-6deg] rounded-md border-[3px] border-leaf-ink px-3 py-1 text-3xl font-bold text-leaf-ink" aria-hidden>{grade}</span>
      </div>
      <div className="relative mt-4 h-3 rounded-full bg-ink/10">
        <div className="h-3 rounded-full bg-sun-deep motion-safe:transition-[width] motion-safe:duration-1000" style={{ width: `${value}%` }} />
        {[50, 65, 80].map((x) => <span key={x} className="absolute top-[-3px] h-[18px] w-px bg-ink/40" style={{ left: `${x}%` }} aria-hidden />)}
      </div>
      <div className="num relative mt-1 h-5 text-[14px] text-mist" aria-hidden>
        {([[0, "0"], [50, "C"], [65, "B"], [80, "A"], [100, "100"]] as const).map(([x, t]) => <span key={t} className="absolute" style={{ left: `${x}%`, transform: `translateX(-${x === 0 ? 0 : x === 100 ? 100 : 50}%)` }}>{t}</span>)}
      </div>
    </div>
  );
}

export default function PassportView({ id }: { id: string }) {
  const { data: p, error } = useApi<Passport>(`/api/pumps/${id}/passport`);
  const months = p ? Object.entries(p.monthly_revenue_rs) : [];
  const maxM = Math.max(1, ...months.map(([, v]) => v));
  const kinds = p ? Object.entries(p.revenue_by_kind_rs).sort((a, b) => b[1] - a[1]) : [];

  return (
    <Shell title="Pump Passport">
      <ErrorNote error={error} />
      <div className="mb-4 flex flex-wrap items-center gap-3 text-[14px]">
        {["P1", "P2", "P3"].map((x) => (
          <Link key={x} href={`/passport/${x}`} aria-current={x === id ? "page" : undefined}
            className={`inline-flex min-h-10 items-center rounded-full border px-4 text-[15px] ${x === id ? "border-ink bg-ink text-paper" : "border-soil text-fog hover:bg-night-3"}`}>Pump {x.slice(1)}</Link>
        ))}
        <Link href="/cluster" className="inline-flex min-h-10 items-center px-1 text-[15px] underline underline-offset-4">All three pumps</Link>
        <a href={`${API}/api/pumps/${id}/passport.pdf`} className="inline-flex min-h-10 items-center rounded-full border border-soil px-4 text-[15px] text-fog hover:bg-night-3 sm:ml-auto">Download as one page (PDF)</a>
      </div>
      {!p ? <div className="h-64 animate-pulse rounded-xl bg-night-2" /> : (
        <div className="grid min-w-0 gap-8 xl:grid-cols-[minmax(0,4fr)_minmax(0,7fr)]">
          <article className="paper perforated relative min-w-0 rounded-b-lg pb-6 pl-7 pr-6 pt-7 text-ink shadow-[0_24px_50px_-20px_rgba(110,80,30,.22)] xl:sticky xl:top-28 xl:self-start" aria-label={`Pump Passport ${p.pump.pump_id}`}>
            <div className="flex items-baseline justify-between gap-3 border-b border-ink/15 pb-3">
              <div>
                <div className="h-lead">Pump Passport</div>
                <div className="num text-[14px] text-mist">{oneName(p.pump.name)}</div>
              </div>
              <SourceTag kind="simulated" />
            </div>
            <div className="mt-5">
            <div className="flex flex-col gap-3">
              <ScoreBar value={p.score.value} grade={p.score.grade} />
              <p className="text-[14px] text-mist">An example of a score a lender could use. The weights are fixed and shown here; the rest comes from the receipts and the list of faults.</p>
            </div>
            <ul className="mt-4 flex flex-col gap-2">
              {Object.entries(p.score.parts).map(([k, v]) => (
                <li key={k}>
                  <div className="flex justify-between gap-3 text-[14px]"><span className="min-w-0">{PART_LABEL[k] ?? k}</span><span className="num shrink-0 text-mist">{fmt.pct(v)} · counts {p.score.weights[k]}</span></div>
                  <div className="mt-1 h-1.5 rounded-full bg-ink/10"><div className="h-1.5 rounded-full bg-sun-deep" style={{ width: `${Math.min(v, 1) * 100}%` }} /></div>
                </li>
              ))}
            </ul>
            <dl className="mt-5 grid grid-cols-2 gap-y-1 border-t border-dashed border-ink/25 pt-3 text-[14px]">
              <dt className="text-mist">Operator</dt><dd className="text-right">{oneName(p.pump.operator)}</dd>
              <dt className="text-mist">Solar panels</dt><dd className="num text-right">{p.pump.kwp} kWp</dd>
              <dt className="text-mist">Receipts</dt><dd className={`text-right ${p.ledger_verified ? "text-leaf-ink" : "text-fault"}`}>{p.ledger_verified ? "all as they were written" : "some were changed"}</dd>
              <dt className="text-mist">Reporting</dt><dd className="text-right">{p.data_health === "live" ? "yes" : p.data_health === "late" ? "late" : "no"}</dd>
              <dt className="text-mist">Borewell</dt><dd className="num text-right">{p.water_quality.label_en}<span className="block text-mist">{p.water_quality.ec_dsm} dS/m of salt</span></dd>
            </dl>
            </div>
          </article>

          <div className="flex min-w-0 flex-col gap-4">
            <Panel title={`Last ${p.period_days} days, to ${longDate(p.as_of)}`}>
              <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
                <Stat label="Sun put to work" value={fmt.n(p.utilisation_kwh_per_kwp_yr)} unit="kWh" sub="for each kWp in a year" tone="sun" />
                <Stat label="Water delivered" value={fmt.n(p.water_m3)} unit="m³" tone="water" sub={`${p.farmers_served} farmers`} />
                <Stat label="Water to tenants" value={fmt.pct(p.tenant_water_share)} sub="of all the water" />
                <Stat label="Income" value={fmt.rs(p.revenue_rs)} sub={`${fmt.n(p.receipts)} receipts`} />
                <Stat label="Ready to run" value={fmt.pct(p.uptime, 1)} sub={`${fmt.n(p.downtime_h, 1)} hours lost to faults`} />
                <Stat label="Faults" value={p.faults.reduce((a, f) => a + f.count, 0)} sub={p.faults.length ? "listed below" : "none"} />
                <Stat label="Repaid on time" value={fmt.pct(p.repayment_on_time)} sub={`${p.after_harvest_credits} credits until the harvest`} />
                <Stat label="Energy" value={fmt.n(p.energy_kwh)} unit="kWh" />
              </div>
            </Panel>
            <Panel title="Income by month" right={<span className="text-[14px] text-mist">from receipts</span>}>
              <div className="flex h-40 items-end gap-1" role="img" aria-label={`Income by month: ${months.map(([m, v]) => `${monthName(m)} ${fmt.rs(v)}`).join(", ")}`}>
                {months.map(([m, v]) => (
                  <div key={m} className="flex min-w-0 flex-1 flex-col items-center gap-1" title={`${monthName(m)}: ${fmt.rs(v)}`}>
                    <div className="flex w-full flex-col-reverse overflow-hidden rounded-t" style={{ height: `${(v / maxM) * 120}px` }}>
                      {Object.keys(KIND).map((k) => {
                        const x = p.monthly_by_kind_rs?.[m]?.[k] ?? 0;
                        return x > 0 ? <div key={k} className={KIND[k].cls} style={{ height: `${(x / v) * 100}%` }} /> : null;
                      })}
                    </div>
                    <span className="text-[14px] text-mist">{monthName(m).slice(0, 3)}</span>
                  </div>
                ))}
              </div>
              <div className="mt-3 flex flex-wrap gap-3 text-[14px]">
                {kinds.map(([k, v]) => (
                  <span key={k} className="flex items-center gap-1.5 text-fog"><span className={`h-2 w-2 rounded-full ${KIND[k]?.cls ?? "bg-mist"}`} />{KIND[k]?.label ?? k} {fmt.rs(v)}</span>
                ))}
              </div>
            </Panel>
            <Panel title="Faults">
              {p.fault_log.length === 0 ? <p className="text-[14px] text-mist">No faults in this time.</p> : (
                <table className="w-full text-[14px]">
                  <thead><tr className="text-left text-mist"><th className="py-1 font-normal">Date</th><th className="font-normal">What happened</th><th className="whitespace-nowrap text-right font-normal">Time lost</th></tr></thead>
                  <tbody>{p.fault_log.map((f, i) => (
                    <tr key={i} className="border-t border-soil"><td className="num whitespace-nowrap py-1.5 pr-3 align-top text-fog">{shortDate(f.at)}</td><td className="py-1.5 pr-2 align-top text-ink">{faultInWords(f.code) ?? "Fault"} <span className="num text-mist">{f.code}</span></td><td className="num whitespace-nowrap py-1.5 text-right align-top text-fog">{f.downtime_h} h</td></tr>
                  ))}</tbody>
                </table>
              )}
            </Panel>
          </div>
        </div>
      )}
    </Shell>
  );
}
