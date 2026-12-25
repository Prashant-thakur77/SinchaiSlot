"use client";

import { useEffect, useRef, useState } from "react";
import { Btn, Panel, SourceTag } from "@/components/ui";
import { postJSON, useApi } from "@/lib/api";
import { bringIntoView } from "@/lib/screen";
import { oneName } from "@/lib/words";

type Load = "pump" | "mill" | "chaff";
type LogRow = { t: number; step: string; detail: string };
type Spec = {
  loads: Record<Load, { config: number; contactor: string; label: string; kw: number; start: string }>;
  dc_side: Record<string, { label: string; device: string; rule: string }>;
  steps: { key: string; label: string; check: string; ref: string }[];
  registers: { mnemonic: string; address: number; description: string }[];
  today: { day: string; changeovers: number };
  label: string;
};
type Run = { log: LogRow[]; ok: boolean; contactors: Record<string, boolean>; config: number; seconds: number };

const ORDER: Load[] = ["pump", "mill", "chaff"];
const KEY: Record<Load, string> = { pump: "K1", mill: "K2", chaff: "K3" };

/** Contactor states implied by how far the sequence has got. */
function contactorsAt(from: Load, to: Load, step: string | null): Record<string, boolean> {
  const all = { K1: false, K2: false, K3: false } as Record<string, boolean>;
  if (!step || step === "stop" || step === "zero") return { ...all, [KEY[from]]: true };
  if (step === "open" || step === "select" || step === "interlock" || step === "failed") return all;
  return { ...all, [KEY[to]]: true };
}

/**
 * Single-line diagram: PV array -> DC bus, which feeds the Altivar drive and, separately, a DC charger for the
 * battery packs. The drive output goes through three interlocked contactors to the pump, mill and chaff cutter.
 */
export function SingleLine({ closed, active, running, batteryOn = false, fault = false, compact = false }: {
  closed: Record<string, boolean>; active: Load | null; running: boolean; batteryOn?: boolean; fault?: boolean; compact?: boolean;
}) {
  const ys: Record<Load, number> = { pump: 50, mill: 120, chaff: 190 };
  const names: Record<Load, [string, string]> = { pump: ["Pump", "setup 0, 3.7 kW"], mill: ["Flour mill", "setup 1, 3.7 kW"], chaff: ["Chaff cutter", "setup 2, 1.5 kW"] };
  const wire = (d: string, live: boolean, color: string) => (
    <g>
      <path d={d} fill="none" stroke="var(--soil)" strokeWidth="5" strokeLinecap="round" />
      {live && <path d={d} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" className="flow-line" style={{ ["--flow-dur" as string]: "1.1s" }} />}
    </g>
  );
  const anyClosed = Object.values(closed).some(Boolean);
  return (
    <svg viewBox="0 0 880 340" className="block h-auto w-full" role="img"
      aria-label={`Single-line diagram. Solar array to a DC bus. The bus feeds the Altivar Solar drive and, separately, a DC charger for battery packs. The drive output goes through interlocked contactors K1 pump, K2 flour mill, K3 chaff cutter. ${fault ? "Stuck closed" : "Closed now"}: ${Object.entries(closed).filter(([, v]) => v).map(([k]) => k).join(", ") || "none"}.`}>
      {/* PV array */}
      <g transform="translate(20,150)">
        <rect width="120" height="70" rx="8" fill="var(--night-3)" stroke="var(--sun)" strokeOpacity=".8" />
        {[0, 1, 2, 3].map((i) => <line key={i} x1={14 + i * 26} x2={14 + i * 26} y1="12" y2="40" stroke="var(--sun)" strokeOpacity=".55" />)}
        <text x="60" y="60" textAnchor="middle" fontSize="14" fill="var(--mist)">Panels, 5 kWp</text>
      </g>
      {wire("M140 185 L 190 185", running || batteryOn, "var(--sun)")}
      {/* DC isolator */}
      <g>
        <line x1="190" y1="185" x2="222" y2="185" stroke="var(--ink)" strokeWidth="2" />
        <circle cx="190" cy="185" r="3" fill="var(--ink)" /><circle cx="222" cy="185" r="3" fill="var(--ink)" />
        {!compact && <text x="206" y="210" textAnchor="middle" fontSize="14" fill="var(--mist)">DC isolator</text>}
      </g>
      {wire("M222 185 L 250 185", running || batteryOn, "var(--sun)")}
      <circle cx="250" cy="185" r="5" fill="var(--ink)" />
      {!compact && <text x="250" y="172" textAnchor="end" fontSize="14" fill="var(--mist)" dx="-8">DC bus</text>}
      {wire("M250 185 L 250 105 L 300 105", running, "var(--sun)")}
      {wire("M250 185 L 250 285 L 300 285", batteryOn, "var(--sun)")}
      {/* Drive */}
      <g transform="translate(300,60)">
        <rect width="130" height="90" rx="8" fill="var(--night-3)" stroke={fault ? "var(--fault)" : "var(--se)"} strokeWidth="2" />
        <text x="65" y="26" textAnchor="middle" fontSize="14" fill="var(--se-ink)">Schneider</text>
        <text x="65" y="46" textAnchor="middle" fontSize="15" fill="var(--ink)">Altivar Solar</text>
        <text x="65" y="66" textAnchor="middle" fontSize="14" fill="var(--mist)">DC in, 3-phase out</text>
        <text x="65" y="82" textAnchor="middle" fontSize="14" fill="var(--mist)">3 motor setups</text>
      </g>
      {/* DC charger and battery bay */}
      <g transform="translate(300,255)">
        <rect width="130" height="60" rx="8" fill="var(--night-3)" stroke="var(--mist)" />
        <text x="65" y="25" textAnchor="middle" fontSize="14" fill="var(--ink)">DC MPPT charger</text>
        <text x="65" y="44" textAnchor="middle" fontSize="14" fill="var(--mist)">spare sun only</text>
      </g>
      {wire("M430 285 L 480 285", batteryOn, "var(--sun)")}
      <g transform="translate(480,255)">
        <rect width="130" height="60" rx="8" fill="var(--night-3)" stroke="var(--mist)" />
        <text x="65" y="25" textAnchor="middle" fontSize="14" fill="var(--ink)">Battery packs</text>
        <text x="65" y="44" textAnchor="middle" fontSize="14" fill="var(--mist)">1 kWh each</text>
      </g>
      {/* AC side: drive output bus and three contactor branches */}
      {wire("M430 105 L 480 105", running && anyClosed, "var(--water)")}
      <line x1="480" x2="480" y1="50" y2="190" stroke="var(--soil)" strokeWidth="5" strokeLinecap="round" />
      {ORDER.map((l) => {
        const y = ys[l];
        const k = KEY[l];
        const on = closed[k];
        const live = running && on && active === l;
        const color = fault ? "var(--fault)" : l === "pump" ? "var(--water)" : "var(--sun)"; // closed after a failure = stuck
        return (
          <g key={l}>
            {wire(`M480 ${y} L 540 ${y}`, live, color)}
            <circle cx="540" cy={y} r="3" fill="var(--ink)" /><circle cx="580" cy={y} r="3" fill="var(--ink)" />
            <line x1="540" y1={y} x2={on ? 580 : 574} y2={on ? y : y - 15} stroke={on ? color : "var(--ink)"} strokeWidth="2.5"
              className="motion-safe:transition-all motion-safe:duration-300" />
            <text x="530" y={y - 10} textAnchor="end" fontSize="14" fill={on && fault ? "var(--fault)" : on ? "var(--ink)" : "var(--mist)"}>{on && fault ? `${k} stuck` : k}</text>
            {wire(`M580 ${y} L 640 ${y}`, live, color)}
            <circle cx="664" cy={y} r="22" fill="var(--night-3)" stroke={on ? color : "var(--soil)"} strokeWidth="2" />
            <text x="664" y={y + 5} textAnchor="middle" fontSize="14" fill="var(--ink)">M</text>
            <text x="698" y={y - 2} fontSize="15" fill="var(--ink)">{names[l][0]}</text>
            <text x="698" y={y + 15} fontSize="14" fill="var(--mist)">{names[l][1]}</text>
          </g>
        );
      })}
      <line x1="560" x2="560" y1="58" y2="182" stroke="var(--mist)" strokeDasharray="3 4" />
      {!compact && <text x="560" y="222" textAnchor="middle" fontSize="14" fill="var(--mist)">K1 to K3 interlocked</text>}
    </svg>
  );
}

/** The same wiring drawn top to bottom, for a phone. */
function SingleLineTall({ closed, active, running, fault }: { closed: Record<string, boolean>; active: Load | null; running: boolean; fault: boolean }) {
  const xs: Record<Load, number> = { pump: 62, mill: 180, chaff: 298 };
  const names: Record<Load, [string, string]> = { pump: ["Pump", "3.7 kW"], mill: ["Flour mill", "3.7 kW"], chaff: ["Chaff cutter", "1.5 kW"] };
  const wire = (d: string, live: boolean, color: string) => (
    <g>
      <path d={d} fill="none" stroke="var(--soil)" strokeWidth="5" strokeLinecap="round" />
      {live && <path d={d} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" className="flow-line" style={{ ["--flow-dur" as string]: "1.1s" }} />}
    </g>
  );
  const box = (x: number, y: number, w: number, a: string, b: string, stroke: string) => (
    <g transform={`translate(${x},${y})`}>
      <rect x={-w / 2} width={w} height="58" rx="10" fill="var(--night-3)" stroke={stroke} strokeWidth="1.5" />
      <text y="25" textAnchor="middle" fontSize="16" fill="var(--ink)">{a}</text>
      <text y="45" textAnchor="middle" fontSize="14" fill="var(--mist)">{b}</text>
    </g>
  );
  return (
    <svg viewBox="0 0 360 520" className="mx-auto block h-auto w-full max-w-[420px]" role="img"
      aria-label={`Single-line diagram. Panels feed the Altivar Solar drive and a battery charger. The drive feeds the pump, the mill or the chaff cutter through interlocked contactors. ${fault ? "Stuck closed" : "Closed now"}: ${Object.entries(closed).filter(([, v]) => v).map(([k]) => k).join(", ") || "none"}.`}>
      {wire("M180 64 L180 104", true, "var(--sun)")}
      {wire("M180 104 L112 104 L112 140", running, "var(--sun)")}
      {wire("M180 104 L282 104 L282 140", true, "var(--sun)")}
      <circle cx="180" cy="104" r="5" fill="var(--ink)" />
      {box(180, 6, 150, "Panels 5 kWp", "DC isolator", "var(--sun)")}
      {box(112, 140, 184, "Altivar Solar", "3 motor setups", "var(--se)")}
      {box(282, 140, 128, "DC charger", "battery packs", "var(--mist)")}
      {wire("M112 198 L112 236", running && Object.values(closed).some(Boolean), "var(--water)")}
      <line x1="62" x2="298" y1="236" y2="236" stroke="var(--soil)" strokeWidth="5" strokeLinecap="round" />
      {ORDER.map((l) => {
        const x = xs[l], k = KEY[l], on = closed[k], live = running && on && active === l;
        const color = fault ? "var(--fault)" : l === "pump" ? "var(--water)" : "var(--sun)";
        return (
          <g key={l}>
            {wire(`M${x} 236 L${x} 270`, live, color)}
            <circle cx={x} cy="270" r="3.5" fill="var(--ink)" /><circle cx={x} cy="314" r="3.5" fill="var(--ink)" />
            <line x1={x} y1="314" x2={on ? x : x - 18} y2={on ? 270 : 276} stroke={on ? color : "var(--ink)"} strokeWidth="3" className="motion-safe:transition-all motion-safe:duration-300" />
            <text x={x + 12} y="297" fontSize="15" fill={on && fault ? "var(--fault)" : on ? "var(--ink)" : "var(--mist)"}>{on && fault ? `${k} stuck` : k}</text>
            {wire(`M${x} 314 L${x} 366`, live, color)}
            <circle cx={x} cy="392" r="26" fill="var(--night-3)" stroke={on ? color : "var(--soil)"} strokeWidth="2.5" />
            <text x={x} y="398" textAnchor="middle" fontSize="17" fill="var(--ink)">M</text>
            <text x={x} y="442" textAnchor="middle" fontSize="16" fill="var(--ink)">{names[l][0]}</text>
            <text x={x} y="462" textAnchor="middle" fontSize="14" fill="var(--mist)">{names[l][1]}</text>
          </g>
        );
      })}
      <text x="180" y="500" textAnchor="middle" fontSize="14" fill="var(--mist)">Only one of K1, K2, K3 can be closed</text>
    </svg>
  );
}

export function Changeover() {
  const { data: spec } = useApi<Spec>("/api/drive/changeover", 15000);
  const [at, setAt] = useState<Load>("pump");
  const [to, setTo] = useState<Load | null>(null);
  const [fault, setFault] = useState<"" | "stuck_closed" | "fails_to_close">("");
  const [run, setRun] = useState<Run | null>(null);
  const [shown, setShown] = useState(0);
  const [busy, setBusy] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const told = useRef<HTMLDivElement>(null);
  const drawn = useRef<HTMLDivElement>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  const go = async (target: Load) => {
    if (timer.current) clearTimeout(timer.current);
    setBusy(true);
    setTo(target);
    setShown(0);
    if (told.current && drawn.current?.offsetParent) bringIntoView(told.current, drawn.current); // a small screen shows the switches and what is said about them
    try {
      const r = await postJSON<Run>("/api/drive/changeover", { start: at, to: target, fault: fault || null });
      setRun(r);
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const play = (i: number) => {
        setShown(i);
        if (i >= r.log.length) {
          if (r.ok) setAt(target);
          setBusy(false);
          return;
        }
        // Replay faster than real time: one simulated second takes 90 ms, at least 260 ms per step.
        const gap = reduce ? 0 : Math.max(260, ((r.log[i]?.t ?? 0) - (r.log[i - 1]?.t ?? 0)) * 90);
        timer.current = setTimeout(() => play(i + 1), gap);
      };
      play(1);
    } catch {
      setBusy(false);
    }
  };

  const rows = run ? run.log.slice(0, shown) : [];
  const last = rows[rows.length - 1]?.step ?? null;
  const failedRun = !busy && run && !run.ok;
  const closed = busy && to ? contactorsAt(at, to, last) : failedRun ? run.contactors : contactorsAt(at, at, null);
  const active: Load | null = busy
    ? last === "start" || last === "running" ? to : last === null || last === "stop" || last === "zero" ? at : null
    : failedRun ? null : at;
  const runningNow = active !== null;
  const done = new Map(rows.map((r) => [r.step, r]));
  const failed = rows.find((r) => r.step === "failed");

  return (
    <Panel id="changeover" title="One drive, three machines: how the switch is made"
      right={<span className="flex items-center gap-2 text-[14px] text-mist"><span className="hidden md:inline">a rehearsal on a second simulated drive</span> <SourceTag kind="simulated" /></span>}>
      <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-3">
        <span className="text-[15px] text-fog">On the drive now: <b className="font-semibold text-ink">{spec?.loads[at]?.label ?? at}</b></span>
        {ORDER.filter((l) => l !== at).map((l) => (
          <Btn key={l} tone="sun" disabled={busy} onClick={() => go(l)}>Switch to {spec?.loads[l]?.label.toLowerCase() ?? l}</Btn>
        ))}
        <label className="text-[14px] text-mist">
          Test a fault{" "}
          <select value={fault} onChange={(e) => setFault(e.target.value as typeof fault)} disabled={busy}
            className="ml-1 min-h-10 rounded-lg border border-soil bg-paper px-2.5 text-[15px] text-ink">
            <option value="">none</option>
            <option value="stuck_closed">contactor stuck closed</option>
            <option value="fails_to_close">contactor will not close</option>
          </select>
        </label>
      </div>
      <div ref={told}>
      {failed ? (
        <p className="mb-4 rounded-lg border border-fault/50 bg-fault/5 px-3 py-2 text-[15px] text-fault" role="alert">
          Stopped after {failed.t.toFixed(1)} seconds: {oneName(failed.detail)}. Nothing restarts until the operator checks the contactor.
        </p>
      ) : (
        <p className="mb-4 min-h-6 text-[15px] text-fog">
          {busy && last ? <><b className="font-semibold text-ink">{oneName(spec?.steps.find((x) => x.key === last)?.label ?? last)}.</b> {oneName(done.get(last)?.detail ?? "")}</>
            : run?.ok ? <>Switched in {Math.round(run.seconds)} seconds, in eight steps. Each one is checked before the next.</>
            : "Eight steps, each one checked before the next. Try it, or let a contactor fail."}
        </p>
      )}
      </div>
      <div ref={drawn} className="xl:hidden"><SingleLineTall closed={closed} active={active} running={runningNow} fault={!!failed} /></div>
      <div className="hidden xl:block">
        <div className="mx-auto max-w-[1040px]"><SingleLine closed={closed} active={active} running={runningNow} batteryOn fault={!!failed} /></div>
      </div>
      <div className="mt-5 grid min-w-0 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="min-w-0">
          <p className="text-[15px] leading-relaxed text-fog">
            The pump, flour mill and chaff cutter share one drive output, but never at the same time. Each motor has its own stored
            setup in the drive and its own contactor; the three contactors are interlocked, so two
            motors can never be on the output together. Our box, not the drive, checks each contactor through its own feedback
            contact. The battery packs are not on the drive at all: a DC charger on the PV bus takes
            only sun the drive leaves unused.
          </p>
          <p className="mt-2 text-[15px] leading-relaxed text-fog">
            At a real pump the mill and the cutter do not start by themselves: somebody beside the machine presses a button, and a horn sounds for
            five seconds. Each of the two has its own emergency stop and a switch that takes a padlock. After an emergency stop, and every morning, a safety relay keeps both off until a person who sees them presses the blue button.
          </p>
          <p className="mt-2 text-[15px] leading-relaxed text-fog">You can switch it here as often as you like. The village pump at the top of the page keeps to its own plan.</p>
          {spec && (
            <p className="mt-2 text-[14px] text-mist">
              Today&apos;s plan switches the output <span className="num text-ink">{spec.today.changeovers}</span> time{spec.today.changeovers === 1 ? "" : "s"}
              {run?.ok ? <>; each switch stops the motors for about <span className="num text-ink">{Math.round(run.seconds)}</span> s</> : null}.
            </p>
          )}
          <details className="mt-4 text-[14px]">
            <summary className="cursor-pointer text-fog underline underline-offset-4">Drive settings used</summary>
            <table className="num mt-2 w-full text-left text-[14px]">
              <tbody>
                {(spec?.registers ?? []).map((r) => (
                  <tr key={r.mnemonic} className="border-t border-soil/60 align-top">
                    <td className="py-1 pr-2 text-ink">{r.mnemonic}</td>
                    <td className="py-1 pr-2 text-mist">{r.address}</td>
                    <td className="py-1 text-mist">{oneName(r.description)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-mist">{spec?.label}</p>
          </details>
        </div>
        <div className="min-w-0">
          <ol className="border-l border-soil text-[14px]" aria-live="polite">
            {(spec?.steps ?? []).map((s, i) => {
              const r = done.get(s.key);
              const now = busy && last === s.key;
              return (
                <li key={s.key} className={`relative py-1.5 pl-5 ${r ? "text-ink" : "text-mist"}`}>
                  <span className={`absolute -left-[5px] top-[12px] h-[9px] w-[9px] rounded-full ${now ? "bg-sun" : r ? "bg-leaf" : "bg-soil"}`} aria-hidden />
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    <span className="num text-[14px] text-mist">{i + 1}</span>
                    <span className="font-medium">{oneName(s.label)}</span>
                    {r && <span className="num text-[14px] text-mist">after {r.t.toFixed(1)} s</span>}
                  </div>
                  <div className="text-[14px] text-mist">{oneName(r ? r.detail : s.check)}</div>
                  {s.ref && <div className="text-[14px] text-mist">{oneName(s.ref)}</div>}
                </li>
              );
            })}
          </ol>
        </div>
      </div>
    </Panel>
  );
}
