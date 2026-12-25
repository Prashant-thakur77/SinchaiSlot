"use client";

import { useMemo, useRef, useState } from "react";
import { BandChart, BandLegend, PAD } from "@/components/BandChart";
import { CloudStory } from "@/components/CloudStory";
import { Gantt } from "@/components/Gantt";
import { Shell } from "@/components/Shell";
import { Btn, ErrorNote, Roll, SourceTag } from "@/components/ui";
import { OPERATOR_TOKEN, fmt, postJSON, useApi } from "@/lib/api";
import { CLOUD } from "@/lib/day";
import { firstDay } from "@/lib/play";
import type { Change, Snapshot } from "@/lib/types";

type WhatIf = {
  water_m3_p50_before: number;
  water_m3_p50_after: number;
  mill_kwh_before: number;
  mill_kwh_after: number;
  battery_kwh_after: number;
  changes: Change[];
};

const HOURS_ALL = Array.from({ length: 25 }, (_, i) => `${String(6 + Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`);

export default function PlannerPage() {
  const { data: snap, error, reload } = useApi<Snapshot>("/api/state", 1500);
  const [from, setFrom] = useState("13:00");
  const [to, setTo] = useState("15:00");
  const [cut, setCut] = useState(50);
  const [placed, setPlaced] = useState(false); // no cloud on the chart before the visitor puts one there
  const [whatIf, setWhatIf] = useState<WhatIf | null>(null);
  const [busy, setBusy] = useState(false);
  const now = useMemo(() => {
    if (!snap) return -1;
    const [h, m] = snap.clock.split(":").map(Number);
    return Math.floor(((h - 6) * 60 + m) / 30);
  }, [snap]);
  const lastDiff = snap?.diffs[snap.diffs.length - 1];
  const moved = new Set((lastDiff?.changes ?? []).map((c) => c.subject));

  const [failed, setFailed] = useState<string | null>(null);
  const simulate = async () => {
    setPlaced(true);
    setBusy(true);
    setFailed(null);
    try {
      setWhatIf(
        await postJSON<WhatIf>("/api/tools/what_if", { args: { cloud_factor: 1 - cut / 100, from_hhmm: from, to_hhmm: to } }, OPERATOR_TOKEN),
      );
    } catch (e) {
      setFailed(e instanceof Error ? e.message : "The plan could not be worked out. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  // Drag across the forecast to place a cloud: x maps to the chart's half-hours.
  const chartRef = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<number | null>(null);
  const idxAt = (clientX: number) => {
    const r = chartRef.current?.getBoundingClientRect();
    if (!r) return 0;
    return Math.max(0, Math.min(24, Math.round(((clientX - r.left - PAD.l) / (r.width - PAD.l - PAD.r)) * 23)));
  };
  const lab = (i: number) => `${String(6 + Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`;
  const fromI = HOURS_ALL.indexOf(from);
  const toI = HOURS_ALL.indexOf(to);
  const at = (i: number) => `calc(${PAD.l}px + (100% - ${PAD.l + PAD.r}px) * ${Math.max(0, Math.min(23, i)) / 23})`;
  const wide = `calc((100% - ${PAD.l + PAD.r}px) * ${Math.max(0, Math.min(23, toI) - Math.max(0, fromI)) / 23})`;

  const spare = (snap?.summary.mill_kwh_p50 ?? 0) + (snap?.summary.chaff_kwh_p50 ?? 0) + (snap?.summary.battery_kwh_p50 ?? 0);

  return (
    <Shell title="Plan for the day">
      <ErrorNote error={error} />
      <CloudStory snap={snap} reload={reload} picture={false} />
      <div className="grid min-w-0 gap-6 xl:grid-cols-[minmax(0,1fr)_280px]">
        <section aria-label="Today's plan" className="min-w-0">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <div className="flex items-center gap-2 text-[14px] text-mist">Plan {snap?.plan_version ?? "–"} of the day, checked against a dim, a middle and a bright sun <SourceTag kind="model" /></div>
              <h2 className="mt-1 text-[clamp(1.5rem,2.3vw,2rem)] font-semibold leading-tight">
                {snap && snap.summary.water_m3_p50 < 0.5 ? "No water is booked today" : <>Water first: <span className="text-water-ink"><Roll value={fmt.n(snap?.summary.water_m3_p50, 0)} /> m³</span> planned</>}{!snap ? "." : spare >= 1
                  ? <>, then <span className="text-sun-ink"><Roll value={fmt.n(spare, 1)} /> kWh</span> for the mill, the cutter and the batteries.</>
                  : <>. It takes all the sun today, so the machines wait.</>}
              </h2>
            </div>
            <span className="num text-[14px] text-mist">Even on a dim day: {fmt.n(snap?.summary.water_m3_p10, 0)} m³</span>
          </div>

          {/* The sky over the plan: drag to place a cloud */}
          <div className="mt-5 rounded-[20px] border border-soil bg-night-2 p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-[18px] font-semibold text-ink">The sun this plan expects</h3>
              <span className="text-[14px] text-mist">Drag across the sky to place a cloud</span>
            </div>
            <div className="mt-2">
            <div
              ref={chartRef}
              className="relative cursor-crosshair touch-none select-none"
              onPointerDown={(e) => { (e.target as HTMLElement).setPointerCapture?.(e.pointerId); const i = idxAt(e.clientX); setDrag(i); setPlaced(true); setFrom(lab(i)); setTo(lab(Math.min(24, i + 1))); setWhatIf(null); }}
              onPointerMove={(e) => { if (drag === null) return; const i = idxAt(e.clientX); setFrom(lab(Math.min(drag, i))); setTo(lab(Math.max(drag, i) + (i === drag ? 1 : 0))); }}
              onPointerUp={() => setDrag(null)}
            >
              {snap && <BandChart labels={snap.forecast.labels} q10={snap.forecast.q10} q50={snap.forecast.q50} q90={snap.forecast.q90} actual={snap.forecast.actual} actualUpTo={now} nowIndex={now} height={210} />}

              {placed && fromI >= 0 && toI > fromI && (
                <div className="pointer-events-none absolute top-[4%] h-[78%] transition-[left,width] duration-150" style={{ left: at(fromI), width: wide }} aria-hidden>
                  <div className="h-full w-full rounded-[40%] bg-[radial-gradient(closest-side,rgba(70,88,96,.78),rgba(70,88,96,0))]" style={{ opacity: 0.35 + cut / 140 }} />
                  <span className="num absolute -top-1 left-1/2 -translate-x-1/2 whitespace-nowrap rounded bg-night/85 px-1.5 text-[14px] text-fog">{from}–{to} · −{cut}% sun</span>
                </div>
              )}
            </div>
            </div>
            <div className="mt-1"><BandLegend /></div>
            <form className="mt-3 flex flex-wrap items-end gap-3 text-[14px]" onSubmit={(e) => { e.preventDefault(); simulate(); }}>
              <label className="flex flex-col gap-1 text-mist">From
                <select value={from} onChange={(e) => { setPlaced(true); setFrom(e.target.value); }} className="num rounded border border-soil bg-night px-2 py-1.5 text-fog">{HOURS_ALL.map((h) => <option key={h}>{h}</option>)}</select>
              </label>
              <label className="flex flex-col gap-1 text-mist">To
                <select value={to} onChange={(e) => { setPlaced(true); setTo(e.target.value); }} className="num rounded border border-soil bg-night px-2 py-1.5 text-fog">{HOURS_ALL.map((h) => <option key={h}>{h}</option>)}</select>
              </label>
              <label className="flex min-w-[160px] flex-1 flex-col gap-1 text-mist">Sun lost under the cloud: <span className="num text-fog">{cut}%</span>
                <input type="range" min={10} max={100} step={10} value={cut} onChange={(e) => { setPlaced(true); setCut(Number(e.target.value)); }} className="accent-[var(--sun-ink)]" />
              </label>
              <Btn type="submit" tone="sun" disabled={busy}>{busy ? "Working it out…" : "What would move?"}</Btn>
            </form>
            {failed && <p role="alert" className="mt-3 text-[15px] text-fault">{failed}</p>}
            {whatIf && (
              <div className="mt-4 border-t border-soil pt-3" role="status">
                <p className="num text-[14px] text-mist">Your cloud: {from}–{to}, {cut}% of the sun lost under it.</p>
                <p className="mt-1 text-[14px] text-fog">
                  Water <span className="num text-water-ink">{fmt.n(whatIf.water_m3_p50_before)} → {fmt.n(whatIf.water_m3_p50_after)} m³</span>, mill <span className="num text-sun-ink">{fmt.n(whatIf.mill_kwh_before, 1)} → {fmt.n(whatIf.mill_kwh_after, 1)} kWh</span>, batteries end at <span className="num">{fmt.n(whatIf.battery_kwh_after, 1)} kWh</span>. Nothing is changed until the real sky does this.
                </p>
                <ul className="mt-2 flex flex-col gap-1 text-[14px] text-mist">
                  {whatIf.changes.length === 0 && <li>No slot would move.</li>}
                  {whatIf.changes.map((c, i) => <li key={i}>{c.reason_en}</li>)}
                </ul>
              </div>
            )}
          </div>

          {/* The plan itself, slot by slot, on the same time axis */}
          <div className="mt-5">
            <h3 className="mb-3 text-[18px] font-semibold text-ink">Who gets the sun, half hour by half hour</h3>
            {snap && <Gantt slots={snap.slots} nowIndex={now} highlight={moved} />}
          </div>
        </section>

        {/* Plan changes as a dated log */}
        <aside aria-label="Why the plan changed" className="min-w-0">
          <h2 className="text-[18px] font-semibold text-ink">Why the plan changed</h2>
          {!snap?.diffs.length && <p className="mt-2 text-sm text-mist">Nothing has changed yet. {!firstDay(snap) ? "The plan is made again when the sky turns out other than the forecast, when somebody books, and when the pump stops." : <>At {CLOUD.at} a cloud comes and the plan is made again with the sky as it is. Press “Go to the cloud” <span className="max-md:hidden">at the top</span><span className="md:hidden">in the menu</span> to see it.</>}</p>}
          <ol className="mt-3 flex flex-col border-l border-soil">
            {[...(snap?.diffs ?? [])].reverse().map((d) => (
              <li key={d.version} className="relative pb-5 pl-5">
                <span className="absolute -left-[5px] top-1 h-[9px] w-[9px] rounded-full bg-water" aria-hidden />
                <div className="num text-[14px] text-water-ink">{d.at} · plan {d.version}</div>
                <div className="text-[14px] text-mist first-letter:uppercase">{d.reason}</div>
                <ul className="mt-2 flex flex-col gap-2 break-words text-[14px]">
                  {d.changes.length === 0 && <li className="text-mist">No slot moved.</li>}
                  {d.changes.map((c, i) => (
                    <li key={i} className="rounded-md bg-night-2 px-3 py-2">
                      <div className="first-letter:uppercase">{c.reason_en}</div>
                      <div className="deva mt-0.5 text-[14px] text-mist" lang="hi">{c.reason_hi}</div>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ol>
        </aside>
      </div>
      <OwnerRules />
    </Shell>
  );
}

/** The rules the planner follows when sun is short, so the pump owner and every farmer can check them. */
function OwnerRules() {
  const rules: [string, string][] = [
    ["Water comes first", "The mill, the chaff cutter and the battery packs get only the sun the bookings cannot use."],
    ["A promised time is kept", "A new booking gets the sun that is still free, never a time somebody else was given. Only a change in the weather moves a promised time, and then the farmer is called."],
    ["If a cloud leaves too little", "Paid water comes before water that is only held, and a crop at flowering before one that can wait. Every farmer who has paid and is due today gets at least one half hour; tenants are seated first."],
    ["The owner's own field", "In the yearly test the owner's own field always gets a yes: nobody shares a pump that leaves their own crop dry. Within a day the owner waits in the same plan as everyone else, and so does a large farmer."],
    ["Nobody is moved at the last moment", "The half hour that is running and the next one stay as they are when the plan changes."],
    ["The groundwater limit is hard", "The season's groundwater limit holds in a dim, a middle and a bright day. The owner cannot sell past it."],
    ["In the yearly test: finish, then start", "A field is promised only if the coming days' sun can finish it, and a field that has been started is finished first. Whoever is left out goes first next time."],
  ];
  return (
    <section aria-labelledby="t-rules" className="mt-8 border-t border-soil pt-6">
      <h2 id="t-rules" className="text-[18px] font-semibold text-ink">Who goes first when the sun is short</h2>
      <p className="mt-1 max-w-[70ch] text-[14px] text-mist">The same rules for the owner and every farmer, printed here so anyone can check a plan against them.</p>
      <dl className="mt-4 grid gap-x-8 gap-y-4 md:grid-cols-2">
        {rules.map(([t, d]) => (
          <div key={t} className="min-w-0">
            <dt className="text-[15px] font-medium text-ink">{t}</dt>
            <dd className="mt-0.5 text-[14px] leading-relaxed text-fog">{d}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
