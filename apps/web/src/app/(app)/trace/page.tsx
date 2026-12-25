"use client";

import { useState } from "react";
import { Shell } from "@/components/Shell";
import { ErrorNote, Panel } from "@/components/ui";
import { useApi } from "@/lib/api";
import { plain, spoken } from "@/lib/day";
import { step } from "@/lib/did";
import { faultInWords } from "@/lib/faults";
import { useNames } from "@/lib/names";

type Call = { name: string; args: Record<string, unknown>; result: Record<string, unknown>; confirm: boolean; confirmed: boolean | null; error: string | null; ms: number };
type Run = { id: string; agent: string; channel: string; user_ref: string | null; input: string; output: string; status: string; language: string; latency_ms: number; at: string; tool_calls: Call[] };

const WHO: Record<string, string> = { saathi: "Saathi, on the phone", copilot: "Fault finder", surya_planner: "Planner", rasid_auditor: "Receipt checker", hisaab: "Accounts", api: "Buttons on these pages" };
const PLACE: Record<string, string> = { ivr: "phone call", whatsapp: "WhatsApp", sms: "SMS", pwa: "operator app", web: "website", callback: "call back" };
const LANG: Record<string, string> = { hi: "Hindi", mai: "Maithili", bho: "Bhojpuri", en: "English" };
/** How a step ended, in a word, and its colours: the dot, then the chip. A step that costs something is first held (`confirm`), then released (`confirmed`). */
const end = (c: Call): [string, string, string] =>
  c.error ? ["Did not work", "bg-fault", "bg-fault/15 text-fault"]
    : c.confirmed ? ["Done after a yes", "bg-leaf", "bg-leaf/20 text-leaf-ink"]
      : c.confirm ? ["Waits for a yes", "bg-sun", "bg-sun/20 text-sun-ink"]
        : ["Done", "bg-water", "bg-night-3 text-fog"];
/** What a button asked for, in a sentence. The rest is named by the step it took. */
const ASKED: Record<string, (a: Record<string, unknown>) => string> = {
  record_payment: (a) => (a.method === "cash" ? "The farmer paid in cash" : "The farmer paid by UPI"),
  seller_answer: (a) => (a.free ? "The other pump can come" : "The other pump cannot come"),
  cash_book: () => "How much money came in today?", harvest_offer: () => "May this farmer pay half after the harvest?",
  pay_after_harvest: () => "Half now, the rest after the harvest", who_booked: () => "Who made this booking?",
  apply_soil_card: () => "Use this soil card for the field", transfer_booking: () => "Move this booking to another pump",
};
const hour = (h: string) => spoken(`${h.padStart(2, "0")}:00`).replace(":00", "");
/** What was asked, as a sentence: spoken words stay as they are, keys and commands are put into words. */
function heard(r: Run): string {
  const t = r.input ?? "";
  if (!t || t === "<callback>") return "Saathi calls back";
  if (/^\d$/.test(t)) return `Pressed ${t}`;
  if (r.agent === "api") {
    const [, tool, args] = /^(\w+)\s*(\{[^]*\})?$/.exec(t) ?? [];
    let a: Record<string, unknown> = {};
    try { a = JSON.parse(args ?? "{}"); } catch {}
    if (tool === "what_if" && a.from_hhmm && a.to_hhmm) return `What if a cloud takes ${Math.round((1 - Number(a.cloud_factor)) * 100)}% of the sun from ${spoken(String(a.from_hhmm))} to ${spoken(String(a.to_hhmm))}?`;
    return tool ? ASKED[tool]?.(a) ?? step(tool, false) : t;
  }
  const cloud = /^what if cloud (\d{1,2})-(\d{1,2}) (\d+)%$/.exec(t);
  if (cloud) return `What if a cloud takes ${cloud[3]}% of the sun from ${hour(cloud[1])} to ${hour(cloud[2])}?`;
  const fault = /^([A-Z][A-Z0-9]*)? ?fault$/.exec(t);
  if (fault) return fault[1] ? `The drive has stopped: ${(faultInWords(fault[1]) ?? "fault").toLowerCase()} (${fault[1]})` : "Is anything wrong with the drive?";
  if (t === "haan") return "Yes";
  return t;
}
/** The answer, with the shorthand of the programs put into words. */
const said = (r: Run) => (r.language !== "en" && !/^[\x00-\x7F]+$/.test(r.output) ? r.output
  : plain(r.output).replace(/ -> /g, " to ").replace(/^Done: \w+$/, "Done.").replace(/(\d+) slot changes\b/, (_, n) => (n === "1" ? "1 booking moves" : `${n} bookings move`)));
const inWords = (c: Call) => step(c.name, c.confirm && !c.confirmed);
const isData = (s: string) => /^\s*[{[]/.test(s);

export default function TracePage() {
  const [agent, setAgent] = useState("all");
  const { data, error } = useApi<Run[]>(`/api/traces?limit=80${agent === "all" ? "" : `&agent=${agent}`}`, 3000);
  const { names } = useNames();
  const [sel, setSel] = useState<string | null>(null);
  const runs = Array.isArray(data) ? data.filter((r) => agent === "all" || r.agent === agent) : null; // the saved copy holds all of them
  const run = runs?.find((r) => r.id === sel) ?? runs?.[0];
  const person = (r: Run) => (r.user_ref ? names.get(r.user_ref) ?? (r.user_ref === "saur_mitra" ? "The operator" : null) : null);
  return (
    <Shell title="Step by step">
      <ErrorNote error={error} />
      <p className="mb-4 max-w-[70ch] text-[16px] leading-relaxed text-fog">
        The assistants listen, talk and plan. Fixed programs do the work. Whatever costs money, water or energy waits for a yes, and here you can see who gave it.
      </p>
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Whose steps to show">
        {["all", ...Object.keys(WHO)].map((a) => (
          <button key={a} type="button" aria-pressed={agent === a} onClick={() => setAgent(a)} className={`min-h-10 rounded-full border px-4 text-[14px] ${agent === a ? "border-ink bg-ink text-paper" : "border-soil text-fog hover:bg-night-3"}`}>{WHO[a] ?? "Everybody"}</button>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <Panel title="What was asked" right={runs && <span className="text-[14px] text-mist">newest first</span>}>
          {runs?.length === 0 && <p className="text-[15px] text-mist">Nothing yet today.</p>}
          <ol className="-mx-2 flex max-h-[38vh] flex-col overflow-y-auto lg:max-h-[70vh]">
            {(runs ?? []).map((r) => (
              <li key={r.id}>
                <button aria-current={run?.id === r.id ? "true" : undefined} onClick={() => setSel(r.id)} className={`w-full rounded-lg px-2.5 py-2 text-left ${run?.id === r.id ? "bg-night-3" : "hover:bg-night"}`}>
                  <span className="flex flex-wrap items-baseline gap-x-2 text-[14px] text-mist">
                    <span className="text-sun-ink">{WHO[r.agent] ?? r.agent}</span>{person(r) && <span>{person(r)}</span>}
                    {r.status !== "ok" && <span className="text-fault">did not finish</span>}
                  </span>
                  <span className="deva block truncate text-[15px]" lang={r.language}>{heard(r)}</span>
                  <span className="block truncate text-[14px] text-mist">{r.tool_calls.map(inWords).join(", ") || "Only an answer"}</span>
                </button>
              </li>
            ))}
          </ol>
        </Panel>
        {run && (
          <Panel title={WHO[run.agent] ?? run.agent} right={<span className="text-[14px] text-mist">{[person(run), PLACE[run.channel], LANG[run.language]].filter(Boolean).join(" · ")}</span>}>
            <div className="flex flex-col gap-5">
              <div>
                <h3 className="text-[14px] text-mist">Asked</h3>
                <p className="deva mt-0.5 break-words text-[17px]" lang={run.language}>{heard(run)}</p>
              </div>
              <ol className="relative ml-2 flex flex-col gap-4 border-l border-soil pl-5" aria-label="Steps">
                {run.tool_calls.map((c, i) => {
                  const [word, dot, chip] = end(c);
                  return (
                    <li key={i} className="relative">
                      <span className={`absolute -left-[26px] top-1.5 h-2.5 w-2.5 rounded-full ${dot}`} aria-hidden />
                      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                        <span className="text-[16px]">{inWords(c)}</span>
                        <span className={`rounded-full px-2.5 py-0.5 text-[14px] ${chip}`}>{word}</span>
                      </div>
                      {c.error && <p className="text-[14px] text-fault">{c.error}</p>}
                      <details className="mt-0.5">
                        <summary className="cursor-pointer py-1 text-[14px] text-mist">What went in and what came out</summary>
                        <pre tabIndex={0} className="num mt-1 max-h-56 overflow-auto rounded-lg bg-night p-3 text-[14px] text-fog">{JSON.stringify({ step: c.name, in: c.args, out: c.result }, null, 1)}</pre>
                      </details>
                    </li>
                  );
                })}
                {run.tool_calls.length === 0 && <li className="text-[15px] text-mist">No step was needed, only an answer.</li>}
              </ol>
              <div>
                <h3 className="text-[14px] text-mist">Answered in {Math.max(1, Math.round(run.latency_ms))} ms</h3>
                {isData(run.output)
                  ? <p className="mt-0.5 text-[15px] text-fog">The result went back to the page that asked.</p>
                  : <p className="deva mt-0.5 break-words text-[17px]" lang={run.language}>{said(run) || "No words were needed."}</p>}
              </div>
            </div>
          </Panel>
        )}
      </div>
    </Shell>
  );
}
