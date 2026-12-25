"use client";

import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Btn, SourceTag } from "@/components/ui";
import { fmt, postJSON, useApi } from "@/lib/api";
import { plain, shortDate } from "@/lib/day";
import { useNames } from "@/lib/names";

type Complaint = { id: number; farmer_id: string | null; kind: string; note: string; status: string; at: string };
type Answer = { answer: string; sql: string | null; columns?: string[]; rows?: (string | number | null)[][]; chart?: boolean };

const EXAMPLES = [
  "How much diesel was not burned in January 2024?",
  "What does the owner keep after costs?",
  "What did pump P1 earn last month?",
  "Water to tenants and landholders",
  "Revenue by service",
  "Energy for the mill and the cutter",
  "Daily water in January 2024",
  "Who was told no today?",
  "पानी कितना दिया?",
];

const LABEL: Record<string, string> = { true: "tenants", "1": "tenants", false: "landholders", "0": "landholders", mill: "flour mill", chaff: "chaff cutter", battery: "battery packs" };

export default function HisaabPage() {
  const [q, setQ] = useState(EXAMPLES[0]);
  const [a, setA] = useState<Answer | null>(null);
  const [busy, setBusy] = useState(false);
  const ask = async (question: string) => {
    setBusy(true);
    setQ(question);
    try {
      setA(await postJSON<Answer>("/api/agents/hisaab", { text: question }));
    } catch (e) {
      setA({ answer: e instanceof Error ? e.message : "No answer came back. Please ask again.", sql: null });
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    const t = setTimeout(() => ask(EXAMPLES[0]), 0);
    return () => clearTimeout(t);
     
  }, []);
  const { data: books } = useApi<{ summary?: { receipts: number; m3: number; water_revenue_rs: number; secondary_revenue_rs: number; first: string; last: string } }>("/api/ledger?limit=5&kind=water");
  const sum = books?.summary;
  const numericCol = a?.columns && a.rows?.length ? a.columns.findLastIndex((_, i) => typeof a.rows![0][i] === "number") : -1;
  const max = numericCol >= 0 ? Math.max(...a!.rows!.map((r) => Number(r[numericCol]) || 0), 1e-9) : 1;
  return (
    <Shell title="Ask the accounts">
      <div className="mx-auto flex max-w-4xl flex-col gap-4">
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Question about the accounts" className="deva min-w-0 flex-1 border-b-2 border-sun/60 bg-transparent px-1 py-2.5 text-[clamp(1.1rem,2.2vw,1.6rem)] outline-none focus:border-sun" />
          <Btn type="submit" tone="sun" className="self-center" disabled={busy}>{busy ? "Asking" : "Ask"}</Btn>
        </form>
        <div className="flex flex-wrap gap-1.5">
          {EXAMPLES.map((e) => (
            <button key={e} onClick={() => ask(e)} className="deva rounded-full border border-soil min-h-9 px-3.5 text-[14px] text-fog hover:bg-night-2">{e}</button>
          ))}
        </div>
        {a && (
          <article className="paper perforated relative rounded-b-lg px-6 pb-6 pt-7 text-ink shadow-[0_24px_50px_-20px_rgba(110,80,30,.22)]" aria-live="polite">
            <div className="flex items-baseline justify-between gap-3 border-b border-ink/15 pb-2">
              <span className="h-lead">The accounts</span>
              <span className="text-[14px] text-ink/60">reads the receipts, cannot change them</span>
            </div>
            <p className="deva mt-3 text-[16px] text-ink/70">{q}</p>
            <p className={`mt-2 ${a.answer.length > 160 ? "text-[18px] leading-[28px]" : "text-[22px] leading-[32px]"}`}>{plain(a.answer)}</p>
            {numericCol >= 0 && a.rows && a.rows.length > 1 && (
              <ul className="mt-4 flex flex-col gap-1.5">
                {a.rows.slice(0, 40).map((r, i) => (
                  <li key={i} className="grid grid-cols-[120px_minmax(0,1fr)_80px] items-center gap-3 text-[14px]">
                    <span className="num truncate text-ink/75">{LABEL[String(r[0])] ?? String(r[0])}</span>
                    <span className="h-2.5 rounded-sm bg-[#1f6f9f]" style={{ width: `${(Number(r[numericCol]) / max) * 100}%` }} />
                    <span className="num text-right">{fmt.n(Number(r[numericCol]))}</span>
                  </li>
                ))}
              </ul>
            )}
            {a.sql && (
              <details className="mt-4">
                <summary className="cursor-pointer text-[14px] text-ink/65">How it was counted</summary>
                <pre tabIndex={0} className="num mt-2 overflow-auto rounded bg-ink/5 p-3 text-[14px] text-ink/80">{a.sql}</pre>
              </details>
            )}
          </article>
        )}
        {sum?.first && (
          <div className="border-t border-soil pt-5">
            <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4" aria-label="What is in the accounts">
              {[["Receipts", fmt.n(sum.receipts)], ["Water given", `${fmt.n(sum.m3)} m³`], ["Paid for water", fmt.rs(sum.water_revenue_rs)], ["Paid for mill and cutter", fmt.rs(sum.secondary_revenue_rs)]].map(([k, v]) => (
                <div key={k}><dt className="text-[14px] text-mist">{k}</dt><dd className="num mt-0.5 text-[20px]">{v}</dd></div>
              ))}
            </dl>
            <p className="mt-3 text-[14px] text-mist">{shortDate(sum.first)} to {shortDate(sum.last)}, all three pumps <SourceTag kind="simulated" /></p>
          </div>
        )}
        <OwnerComplaints />
      </div>
    </Shell>
  );
}

/** Complaints about the operator do not go to the operator: the pump's owner reads them here. */
function OwnerComplaints() {
  const { data } = useApi<Complaint[]>("/api/issues?owner=1", 5000);
  const { names } = useNames();
  if (!data) return null;
  return (
    <section aria-label="Complaints for the owner" className="mt-6 border-t border-soil pt-5">
      <h2 className="text-[18px] font-semibold">Complaints for the owner</h2>
      <p className="mt-1 max-w-[62ch] text-[15px] text-fog">When a farmer says that the operator took too much money, only the owner of the pump sees it, here. Paid water that did not all reach the field is shown to both.</p>
      {data.length === 0 ? <p className="mt-3 text-[15px] text-mist">No complaints today.</p> : (
        <ul className="mt-3 flex flex-col gap-2">
          {data.map((c) => (
            <li key={c.id} className="rounded-xl border border-soil bg-night-2 px-4 py-3 text-[15px]">
              <b className="font-semibold">{(c.farmer_id && names.get(c.farmer_id)) || "A farmer"}</b> <span className="text-mist">· {c.kind === "short_water" ? "water did not all reach the field" : "asked for more money"} · {shortDate(c.at)} · {c.status}</span>
              {c.note && <span className="deva mt-0.5 block break-words text-fog">{c.note}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
