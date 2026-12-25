"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Cheat } from "@/components/Cheat";
import { Receipt } from "@/components/Receipt";
import { Shell } from "@/components/Shell";
import { Btn, ErrorNote, Roll, SourceTag } from "@/components/ui";
import { API, fmt, getJSON, useApi } from "@/lib/api";
import { plain, shortDate } from "@/lib/day";
import { useNames } from "@/lib/names";
import type { LedgerRow } from "@/lib/types";

type Summary = {
  receipts: number;
  m3: number;
  pump_kwh: number;
  secondary_kwh: number;
  diesel_l_avoided: number;
  co2_kg_avoided: number;
  farmers_served: number;
  tenant_farmers_served: number;
  own_field_m3?: number;
  water_revenue_rs: number;
  secondary_revenue_rs: number;
  merkle_root: string;
  first: string;
  last: string;
};
type Problem = { receipt_id: string | null; seq: number | null; field: string; said: unknown; should: unknown; what: string };
type Verify = { ok: boolean; checked: number; head?: string; n_problems: number; problems: Problem[]; ms?: number };
type Claim = { funder: string; period: string[]; totals: Summary; subsidy_equivalent_rs: number; status: string; label?: string | null; method: { water: string; own_field?: string } };
type Audit = { n_findings: number; findings: { receipt_id: string | null; rule: string; severity: string; detail: string }[] };

const KIND: Record<string, string> = { water: "water", mill: "flour mill", chaff: "chaff cutter", battery: "battery packs" };
const FIELD: Record<string, string> = { m3: "water", amount_rs: "amount", kwh: "energy", start: "start", end: "end", farmer_ref: "farmer", tenant: "tenant", kind: "what it is for" };
const odd = (detail: string) => plain(detail === "statistical outlier among receipts" ? "looks unlike the other receipts" : detail);
const sentence = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();
const show = (v: unknown) => (typeof v === "number" ? fmt.n(v, 2) : String(v ?? "nothing"));

export default function LedgerPage() {
  const [kind, setKind] = useState<"" | "water" | "mill" | "chaff">("water");
  const { data, error, reload } = useApi<{ total: number; rows: LedgerRow[]; summary: Summary }>("/api/ledger?limit=5&kind=water", 4000);
  const { data: table } = useApi<{ total: number; rows: LedgerRow[] }>(`/api/ledger?limit=60${kind && `&kind=${kind}`}`, 4000);
  const { data: c } = useApi<Record<string, { value: number } | undefined>>("/api/constants");
  const { data: proof } = useApi<{ setup?: { households?: number } }>("/api/proof");
  const { names, owners } = useNames();
  const [verify, setVerify] = useState<Verify | null>(null);
  const [claim, setClaim] = useState<Claim | null>(null);
  const [audit, setAudit] = useState<Audit | null>(null);
  const [from, setFrom] = useState("2024-01-01");
  const [to, setTo] = useState("2024-03-31");
  const [failed, setFailed] = useState<string | null>(null);
  const [scan, setScan] = useState<number | null>(null); // index of the receipt the scan line is on
  const s = data?.summary;
  const roll = (data?.rows ?? []).slice(0, 5); // the saved copy holds more

  const runVerify = async () => {
    setVerify(null);
    setFailed(null);
    const result = getJSON<Verify>("/api/ledger/verify");
    result.catch(() => {}); // reported below, after the scan line has passed
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!reduce) {
      for (let i = 0; i <= roll.length; i++) {
        setScan(i);
        await new Promise((r) => setTimeout(r, 170));
      }
    }
    try {
      setVerify(await result);
    } catch (e) {
      setFailed(e instanceof Error ? e.message : "The check did not finish. Please try again.");
    } finally {
      setScan(null);
    }
  };
  // How far down the table the reader has come, so that it says itself that there is more.
  const box = useRef<HTMLDivElement>(null);
  const [upTo, setUpTo] = useState(0);
  const count = useCallback(() => {
    const end = box.current?.getBoundingClientRect().bottom ?? 0;
    setUpTo([...(box.current?.querySelectorAll("tbody tr") ?? [])].filter((r) => r.getBoundingClientRect().bottom <= end + 2).length);
  }, []);
  useEffect(() => {
    const t = setTimeout(count, 0);
    window.addEventListener("resize", count);
    return () => { clearTimeout(t); window.removeEventListener("resize", count); };
  }, [table, count]);
  const changed = new Set(verify?.problems.map((p) => p.receipt_id));
  const stampFor = (i: number): "verified" | "pending" | "checking" | "changed" =>
    scan === null ? (!verify ? "pending" : changed.has(roll[i]?.receipt_id) ? "changed" : "verified") : i < scan ? "verified" : i === scan ? "checking" : "pending";

  return (
    <Shell title="Receipts">
      <ErrorNote error={error} />
      <div className="grid min-w-0 gap-8 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        {/* Left: the books */}
        <div className="flex min-w-0 flex-col gap-6 xl:sticky xl:top-28 xl:self-start">
          <div className="min-h-[150px] md:min-h-[170px]">
            <div className="text-[14px] text-mist">Solar water on receipts</div>
            <div className="num mt-2 text-[clamp(3.4rem,7vw,6.5rem)] leading-none text-water-ink"><Roll value={fmt.n(s?.m3)} /><span className="ml-2 text-lg text-mist">m³</span></div>
            <div className="num mt-2 text-[14px] text-mist">{fmt.n(s?.receipts)} receipts · 3 pumps{s?.first ? ` · ${shortDate(s.first)} to ${shortDate(s.last)}` : ""} <SourceTag kind="simulated" /></div>
            {c?.households_per_pump && proof?.setup?.households && (
              <p className="mt-2 max-w-[60ch] text-[15px] text-mist" data-testid="smaller">This village is smaller than the one in the comparison: {fmt.n(c.households_per_pump.value)} households at a pump, not {fmt.n(proof.setup.households)}. So its totals are smaller too.</p>
            )}
          </div>
          <dl className="grid grid-cols-2 border-y border-dashed border-fog/25 sm:grid-cols-4">
            {[
              ["Diesel not burned", fmt.n(s?.diesel_l_avoided, 0), "L"],
              ["CO₂ not released", fmt.n(s?.co2_kg_avoided), "kg"],
              ["Mill, cutter, batteries", fmt.n(s?.secondary_kwh), "kWh"],
              ["Farmers served", `${s?.farmers_served ?? "–"}`, `${s?.tenant_farmers_served ?? "–"} tenants`],
            ].map(([k, v, u]) => (
              <div key={k} className="py-3 pr-3">
                <dt className="text-[14px] text-mist">{k}</dt>
                <dd className="num mt-1 text-xl text-ink">{v}<span className="ml-1 whitespace-nowrap text-[14px] text-mist">{u}</span></dd>
              </div>
            ))}
          </dl>

          <section aria-label="Integrity">
            <h2 className="text-[20px] font-semibold text-ink">Has anything been changed?</h2>
            <p className="mt-1 text-[15px] leading-relaxed text-fog">Every receipt is sealed when it is written, and each seal holds the one before it. The check goes through all of them and names what was changed, deleted or moved.</p>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <Btn tone="sun" onClick={runVerify} disabled={scan !== null}>{scan !== null ? "Checking…" : "Check every receipt"}</Btn>
              <Btn onClick={async () => setAudit(await getJSON<Audit>("/api/ledger/audit"))}>Look for odd readings</Btn>
            </div>
            {scan !== null && (
              <div className="num mt-3 text-[14px] text-sun-ink" aria-live="off">
                checking <Roll value={fmt.n(Math.round(((s?.receipts ?? 0) * scan) / Math.max(1, roll.length)))} /> of {fmt.n(s?.receipts)} receipts…
              </div>
            )}
            {failed && <p role="alert" className="mt-3 text-[15px] text-fault">{failed}</p>}
            {verify && (
              <div role="status" data-testid="verify" className={`mt-3 rounded-xl border px-4 py-3 text-[15px] ${verify.ok ? "border-se/50 text-se-ink" : "border-fault/60 text-fault"}`}>
                <b className="font-semibold">{verify.ok ? `All ${fmt.n(verify.checked)} receipts are as they were written.` : `${verify.n_problems === 1 ? "1 change" : `${fmt.n(verify.n_problems)} changes`} found in ${fmt.n(verify.checked)} receipts.`}</b>
                {!verify.ok && (
                  <ul className="num mt-1.5 flex flex-col gap-1">
                    {verify.problems.slice(0, 6).map((p, i) => <li key={i}>{p.receipt_id ?? "The end of the list"}: {p.field === "row" || p.field === "position" || p.field === "head" ? p.what : `${FIELD[p.field] ?? p.field} says ${show(p.said)}${p.should === null ? `; ${p.what}` : `, was written as ${show(p.should)}`}`}</li>)}
                  </ul>
                )}
              </div>
            )}
            {audit && (
              <div className="mt-3 text-[14px]">
                <div className="text-mist">{audit.n_findings === 0 ? "No odd readings found." : audit.n_findings === 1 ? "1 reading to look at." : `${audit.n_findings} readings to look at.`} Checked against what the pump can do and against each other.</div>
                <ul className="mt-1 max-h-40 overflow-y-auto" tabIndex={0}>
                  {audit.findings.map((f, i) => (
                    <li key={i} className="num text-[14px]"><span className={f.severity === "high" ? "text-fault" : "text-sun-ink"}>{f.receipt_id ?? "No receipt"}</span>: {odd(f.detail)}</li>
                  ))}
                </ul>
              </div>
            )}
          </section>
          <Cheat rows={roll} onChanged={() => { setVerify(null); void reload(); }} />

          <section aria-label="A claim for a funder">
            <h2 className="text-[18px] font-semibold text-ink">Turn receipts into a claim</h2>
            <form className="mt-2 flex flex-wrap items-end gap-3 text-[14px]" onSubmit={async (e) => { e.preventDefault(); setClaim(await getJSON<Claim>(`/api/ledger/claim?from_date=${from}&to_date=${to}`)); }}>
              <label className="flex flex-col gap-1 text-mist">From<input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="min-h-10 rounded-lg border border-soil bg-paper px-2.5 text-[15px] text-ink" /></label>
              <label className="flex flex-col gap-1 text-mist">To<input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="min-h-10 rounded-lg border border-soil bg-paper px-2.5 text-[15px] text-ink" /></label>
              <Btn type="submit" tone="sun">Build claim</Btn>
              <a className="inline-flex min-h-10 items-center underline underline-offset-4 hover:text-ink" href={`${API}/api/ledger/report.pdf`}>PDF for a funder</a>
              <a className="inline-flex min-h-10 items-center underline underline-offset-4 hover:text-ink" href={`${API}/api/ledger/export.csv`}>Table (CSV)</a>
            </form>
            {claim && (
              <div className="paper mt-4 rounded-md py-4 pl-6 pr-4 text-ink">
                <div className="flex items-baseline justify-between"><span className="font-display text-[22px]">Claim</span><span className="num text-[14px] opacity-70">{shortDate(claim.period[0])} to {shortDate(claim.period[1])}</span></div>
                <dl className="num mt-2 grid grid-cols-2 gap-y-1 text-[14px]">
                  <dt className="opacity-70">Water</dt><dd className="text-right">{fmt.n(claim.totals.m3)} m³</dd>
                  <dt className="opacity-70">Diesel not burned</dt><dd className="text-right">{fmt.n(claim.totals.diesel_l_avoided, 1)} L</dd>
                  <dt className="opacity-70">What the state pays for that diesel</dt><dd className="text-right">{fmt.rs(claim.subsidy_equivalent_rs)}</dd>
                  <dt className="opacity-70">Receipts</dt><dd className="text-right">{fmt.n(claim.totals.receipts)}</dd>
                </dl>
                <p className="mt-2 border-t border-dashed border-ink/25 pt-2 text-[14px] opacity-75">{claim.status}. {claim.label && `${sentence(claim.label)}. `}{plain(claim.method.water)}.{claim.method.own_field && ` ${plain(claim.method.own_field)}.`}{c?.bihar_diesel_subsidy_rs_per_l && <> Bihar pays ₹{c.bihar_diesel_subsidy_rs_per_l.value} a litre towards diesel. Paying it for solar water would need a change of the rule.</>}</p>
              </div>
            )}
          </section>
        </div>

        {/* Right: the roll */}
        <section aria-label="Latest water receipts" className="relative min-w-0">
          <h2 className="mb-4 text-[18px] font-semibold text-ink">Latest water receipts</h2>
          <ol className="relative mx-auto flex max-w-[440px] flex-col gap-4 pl-10">
            <span className="absolute bottom-6 left-[11px] top-6 w-px bg-[repeating-linear-gradient(to_bottom,var(--sun)_0_6px,transparent_6px_10px)] opacity-60" aria-hidden />
            {scan !== null && (
              <span className="pointer-events-none absolute -left-2 -right-2 z-10 h-[3px] rounded-full bg-sun shadow-[0_0_24px_6px_rgba(245,184,61,.45)] transition-[top] duration-150" style={{ top: `${(scan / Math.max(1, roll.length)) * 100}%` }} aria-hidden />
            )}
            {!data && [0, 1, 2].map((k) => <li key={k} className="paper h-[268px] rounded-b-md opacity-20" aria-hidden />)}
            {roll.map((r, i) => (
              <li key={r.seq} className="relative">
                <span className={`absolute -left-10 top-5 h-6 w-6 rounded-full border-2 ${stampFor(i) === "verified" ? "border-leaf-ink bg-leaf" : stampFor(i) === "changed" ? "border-fault bg-fault" : "border-sun-deep bg-night"}`} aria-hidden />
                <Receipt r={r} fresh={i === 0} stamp={stampFor(i)} who={names.get(r.farmer_ref ?? "")} own={owners.has(r.farmer_ref ?? "")} />
              </li>
            ))}
          </ol>
        </section>
      </div>

      <section aria-label="All receipts" className="mt-10">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-[18px] font-semibold text-ink">Every receipt <span className="num font-normal text-mist">({fmt.n(table?.total)}, latest 60 shown)</span></h2>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Which receipts to show">
            {([["water", "Water"], ["mill", "Flour mill"], ["chaff", "Chaff cutter"], ["", "All"]] as const).map(([k, label]) => (
              <button key={label} type="button" aria-pressed={kind === k} onClick={() => setKind(k)} className={`min-h-9 rounded-full border px-4 text-[14px] ${kind === k ? "border-ink bg-ink text-paper" : "border-soil text-fog hover:bg-night-3"}`}>{label}</button>
            ))}
          </div>
        </div>
        <p className="mb-2 text-[14px] text-mist">Diesel not burned is counted at {c?.diesel_l_per_hour_5hp?.value ?? "–"} litre for each hour of a 5 HP diesel pump, and {fmt.n(c?.co2_kg_per_l_diesel?.value, 2)} kg of CO₂ a litre.{s?.own_field_m3 ? ` The ${fmt.n(s.own_field_m3)} m³ on the pump owners' own fields count none: they had solar water before.` : ""} <SourceTag kind="published" /></p>
        <div ref={box} onScroll={count} className="max-h-[420px] overflow-auto border-y border-soil" tabIndex={0} role="region" aria-label="All receipts table">
          <table className="num w-full min-w-[860px] text-[14px]">
            <thead className="sticky top-0 bg-night text-left text-mist">
              <tr>{["Receipt", "Pump", "For", "Start", "Farmer", "m³", "kWh", "Diesel L", "₹", "Seal"].map((h) => <th key={h} className="py-1.5 font-normal">{h}</th>)}</tr>
            </thead>
            <tbody>
              {(table?.rows ?? []).map((r) => (
                <tr key={r.seq} className="border-t border-soil/60 hover:bg-night-2">
                  <td className="py-1.5">{r.receipt_id}</td>
                  <td className="text-mist">{r.pump_id}</td>
                  <td className={r.kind === "water" ? "text-water-ink" : "text-sun-ink"}>{KIND[r.kind] ?? r.kind}</td>
                  <td className="whitespace-nowrap pr-3">{shortDate(r.start)}, {r.start.slice(11, 16)}</td>
                  <td className="whitespace-nowrap pr-3">{r.farmer_ref ? names.get(r.farmer_ref) ?? r.farmer_ref : "–"}{r.tenant ? " (tenant)" : owners.has(r.farmer_ref ?? "") ? " (pump owner)" : ""}</td>
                  <td>{r.m3.toFixed(1)}</td>
                  <td>{r.kwh.toFixed(2)}</td>
                  <td>{r.diesel_l_avoided.toFixed(2)}</td>
                  <td>{r.amount_rs.toFixed(0)}</td>
                  <td className="text-mist">{r.hash.slice(0, 10)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!!table?.rows.length && <p className="num mt-2 text-[15px] text-fog" data-testid="up-to">{upTo} of {table.rows.length}{upTo < table.rows.length ? ", scroll for more" : ""}</p>}
      </section>
    </Shell>
  );
}
