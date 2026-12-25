"use client";

import { Panel } from "@/components/ui";
import { fmt, useApi, useNumbers } from "@/lib/api";
import { oneName } from "@/lib/words";

type Design = {
  panels: { count: number; wp: number; kwp: number };
  checks: { name: string; value: string; limit: string; ok: boolean; source: string; own: boolean }[];
  mnre: { asks: string; where: string; met: "yes" | "partly" | "no"; how: string }[];
  bom: { part: string; ref: string; qty: number; rs: number; kind: "listed" | "allowance"; seen?: string; source: string; why: string }[];
  bom_total_rs: number;
  bom_listed_rs: number;
  bom_allowance_rs: number;
};
type Firmware = { what: string; not_shown: string; results: { rule: string; passed: boolean }[] };

const MET = { yes: ["Met", "text-leaf-ink"], partly: ["Partly", "text-sun-ink"], no: ["Not yet", "text-fault"] } as const;

/** The engineering behind the kit: is it safe on this drive, how does it stand against the ministry's draft rule, what does it cost. */
export function DesignPack() {
  const { data: d } = useApi<Design>("/api/design");
  const both = (useNumbers()?.payback?.rows as { key: string; rs: number }[] | undefined)?.find((r) => r.key === "laid")?.rs;
  if (!d) return null;
  const limits = d.checks.filter((c) => !c.own);
  const holds = limits.filter((c) => c.ok).length;
  const met = d.mnre.filter((m) => m.met === "yes").length;
  return (
    <>
      <Panel fold id="design" title="Do the panels and motors suit this drive?" right={`${holds} of ${limits.length} limits hold`}>
        <p className="text-[15px] leading-relaxed text-fog">{d.panels.count} panels of {d.panels.wp} W in one string on the 4 kW Altivar Solar. The limits are from the makers&apos; own manuals and data sheets, page by page. The last {d.checks.length - limits.length} lines are rules of our own, or parts we counted.</p>
        <ul className="mt-3" role="list">
          {[...limits, ...d.checks.filter((c) => c.own)].map((c) => (
            <li key={c.name} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 border-t border-soil py-2.5 text-[15px]">
              <span>{c.name}</span>
              <b className={`num text-right font-semibold ${c.ok ? "text-leaf-ink" : "text-fault"}`}>{c.value}</b>
              <span className="col-span-2 text-[14px] text-mist">{c.limit} ({c.source})</span>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel fold id="ministry" title="What does the solar ministry ask?" right={`${met} of ${d.mnre.length} met`}>
        <p className="text-[15px] leading-relaxed text-fog">India&apos;s new and renewable energy ministry has drafted a rule for one controller that runs several farm machines. It is a draft and not in force. We checked the kit against it.</p>
        <ul className="mt-3" role="list">
          {d.mnre.map((m) => (
            <li key={m.asks} className="border-t border-soil py-2.5">
              <details>
                <summary className="flex cursor-pointer items-baseline justify-between gap-4 text-[15px]"><span>{m.asks}</span><b className={`shrink-0 font-semibold ${MET[m.met][1]}`}>{MET[m.met][0]}</b></summary>
                <p className="mt-1 text-[14px] leading-relaxed text-fog">{oneName(m.how)} <span className="text-mist">({m.where})</span></p>
              </details>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel fold id="cost" title="What does the kit cost?" right={`${fmt.rs(d.bom_total_rs)}, without mill and cutter`}>
        <p className="max-w-3xl text-[15px] leading-relaxed text-fog">Prices we saw in lists and shops {fmt.rs(d.bom_listed_rs)}, allowances {fmt.rs(d.bom_allowance_rs)}, and 18% GST. The flour mill and the chaff cutter are bought beside it{both ? <>; with both it comes to {fmt.rs(both)}</> : null}. No supplier has quoted yet.</p>
        <ul className="mt-3 gap-x-10 md:columns-2" role="list">
          {d.bom.map((b) => (
            <li key={b.part} className="grid break-inside-avoid grid-cols-[minmax(0,1fr)_auto] gap-x-4 border-t border-soil py-2.5 text-[15px]">
              <span>{oneName(b.part)}</span>
              <span className="num text-right">{fmt.rs(b.rs * b.qty)}</span>
              <span className="num col-span-2 text-[14px] text-mist">
                {[b.ref, b.qty > 1 && `${b.qty} at ${fmt.rs(b.rs)}`].filter(Boolean).map((t) => `${t}, `)}
                {b.kind === "allowance" ? "our allowance" : /^https?:/.test(b.source) ? <a href={b.source} className="underline underline-offset-4">{b.seen ?? "price list"}</a> : b.source}
              </span>
            </li>
          ))}
        </ul>
      </Panel>
    </>
  );
}

/** The rules the box must keep, run on its own program in an emulator. */
export function FirmwarePanel() {
  const { data: fw } = useApi<Firmware>("/api/firmware");
  if (!fw) return null;
  return (
        <Panel fold id="firmware" title="Has the program of the box been run?" right={`In an emulator: ${fw.results.filter((r) => r.passed).length} of ${fw.results.length} rules hold`}>
          <p className="text-[15px] leading-relaxed text-fog">Yes, in an emulator: the same program that would be loaded on the ESP32 board, talking Modbus to the simulated drive.</p>
          <ul className="mt-3 gap-x-10 xl:columns-2" role="list">
            {fw.results.map((r) => (
              <li key={r.rule} className="flex break-inside-avoid gap-3 border-t border-soil py-2.5 text-[15px] leading-snug">
                <span className={r.passed ? "text-leaf-ink" : "text-fault"} aria-label={r.passed ? "holds" : "fails"}>{r.passed ? "✓" : "✗"}</span><span>{oneName(r.rule)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[14px] text-mist">{oneName(fw.not_shown)}</p>
        </Panel>
  );
}
