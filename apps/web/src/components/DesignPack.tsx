"use client";

import { Panel } from "@/components/ui";
import { fmt, useApi } from "@/lib/api";

type Design = {
  panels: { count: number; wp: number; kwp: number };
  checks: { name: string; value: string; limit: string; ok: boolean; source: string }[];
  mnre: { asks: string; where: string; met: "yes" | "partly" | "no"; how: string }[];
  bom: { part: string; ref: string; qty: number; rs: number; kind: "listed" | "allowance"; source: string; why: string }[];
  bom_total_rs: number;
  bom_listed_rs: number;
  bom_allowance_rs: number;
};
type Firmware = { what: string; not_shown: string; results: { rule: string; passed: boolean }[] };

const MET = { yes: ["Met", "text-se-ink"], partly: ["Partly", "text-sun-ink"], no: ["Not yet", "text-fault"] } as const;

/** The engineering behind the kit: is it safe on this drive, does it meet the ministry's rules, what does it cost. */
export function DesignPack() {
  const { data: d } = useApi<Design>("/api/design");
  if (!d) return null;
  const holds = d.checks.filter((c) => c.ok).length;
  const met = d.mnre.filter((m) => m.met === "yes").length;
  return (
    <div className="mt-4 grid min-w-0 gap-4 xl:grid-cols-2">
      <Panel id="design" title="Will it hold on this drive?" right={<span className="text-[14px] text-mist">{holds} of {d.checks.length} hold</span>}>
        <p className="text-[15px] leading-relaxed text-fog">{d.panels.count} panels of {d.panels.wp} W in one string on the 4 kW Altivar Solar. Limits are from Schneider&apos;s own manuals, page by page.</p>
        <ul className="mt-3" role="list">
          {d.checks.map((c) => (
            <li key={c.name} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 border-t border-soil py-2.5 text-[15px]">
              <span>{c.name}</span>
              <b className={`num text-right font-semibold ${c.ok ? "text-se-ink" : "text-fault"}`}>{c.value}</b>
              <span className="col-span-2 text-[13px] text-mist">{c.limit} ({c.source})</span>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title="What the solar ministry asks" right={<span className="text-[14px] text-mist">{met} of {d.mnre.length} met</span>}>
        <p className="text-[15px] leading-relaxed text-fog">India&apos;s new and renewable energy ministry has a specification for one controller that runs several farm machines. We checked the kit against it.</p>
        <ul className="mt-3" role="list">
          {d.mnre.map((m) => (
            <li key={m.asks} className="border-t border-soil py-2.5">
              <details>
                <summary className="flex cursor-pointer items-baseline justify-between gap-4 text-[15px]"><span>{m.asks}</span><b className={`shrink-0 font-semibold ${MET[m.met][1]}`}>{MET[m.met][0]}</b></summary>
                <p className="mt-1 text-[14px] leading-relaxed text-fog">{m.how} <span className="text-mist">({m.where})</span></p>
              </details>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title="What the kit costs" className="xl:col-span-2" right={<b className="num text-[18px]">{fmt.rs(d.bom_total_rs)}</b>}>
        <p className="max-w-3xl text-[15px] leading-relaxed text-fog">Listed prices {fmt.rs(d.bom_listed_rs)}, allowances {fmt.rs(d.bom_allowance_rs)}, and 18% GST. No supplier has quoted yet.</p>
        <ul className="mt-3 gap-x-10 md:columns-2" role="list">
          {d.bom.map((b) => (
            <li key={b.part} className="grid break-inside-avoid grid-cols-[minmax(0,1fr)_auto] gap-x-4 border-t border-soil py-2.5 text-[15px]">
              <span>{b.part}</span>
              <span className="num text-right">{fmt.rs(b.rs * b.qty)}</span>
              <span className="num col-span-2 text-[13px] text-mist">
                {[b.ref, b.qty > 1 && `${b.qty} at ${fmt.rs(b.rs)}`].filter(Boolean).map((t) => `${t}, `)}
                {b.kind === "allowance" ? "our allowance" : /^https?:/.test(b.source) ? <a href={b.source} className="underline underline-offset-4">price list</a> : b.source}
              </span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

/** The rules the controller must keep, run on its own program in an emulator. */
export function FirmwarePanel() {
  const { data: fw } = useApi<Firmware>("/api/firmware");
  if (!fw) return null;
  const list = (rows: Firmware["results"]) => (
    <ul role="list">
      {rows.map((r) => (
        <li key={r.rule} className="flex gap-3 border-t border-soil py-2.5 text-[15px] leading-snug">
          <span className={r.passed ? "text-se-ink" : "text-fault"} aria-label={r.passed ? "holds" : "fails"}>{r.passed ? "✓" : "✗"}</span><span>{r.rule}</span>
        </li>
      ))}
    </ul>
  );
  return (
        <Panel id="firmware" title="Has the controller been run?" right={<span className="text-[14px] text-mist">{fw.results.filter((r) => r.passed).length} of {fw.results.length} rules hold</span>}>
          <p className="text-[15px] leading-relaxed text-fog">Yes, in an emulator: the same program that would be loaded on the ESP32 board, talking Modbus to the simulated drive.</p>
          <div className="mt-3">{list(fw.results.slice(0, 5))}</div>
          {fw.results.length > 5 && (
            <details className="border-t border-soil pt-2.5">
              <summary className="cursor-pointer text-[15px] text-fog underline underline-offset-4">The other {fw.results.length - 5} rules, with the mill and the switch</summary>
              <div className="mt-2.5">{list(fw.results.slice(5))}</div>
            </details>
          )}
          <p className="mt-2 text-[14px] text-mist">{fw.not_shown}</p>
        </Panel>
  );
}
