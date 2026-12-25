"use client";

import { area, curveMonotoneX, line } from "d3-shape";
import { useEffect, useMemo, useRef, useState } from "react";
import { Motif } from "@/components/Art";
import { DayBars, DayHours, DayKey } from "@/components/DayBars";
import { SourceTag } from "@/components/ui";
import { longDate, spoken } from "@/lib/day";
import { blocks, type Half as Slot, hhmm, MACHINE, min, pct, ran, short, whose } from "@/lib/plan";
import type { LedgerRow } from "@/lib/types";

type Call = { name: string; language: string; text: string; text_en?: string | null; at: string };
export type Replay = {
  day: string;
  cloud_at: string;
  callbacks: Call[];
  frames: { at: string; why: string; changes: string[]; slots: Slot[] }[];
  sun: { labels: string[]; q10: number[]; q50: number[]; q90: number[]; actual: number[] };
  receipt: LedgerRow;
  receipts: { kind: string; start: string; end: string; m3: number; kwh: number; amount_rs: number }[];
};
/** A server or a saved copy from before a change may hold an older day. The page then does without it. */
export const whole = (r: Partial<Replay> | null | undefined): Replay | null => (r?.frames?.length && r.sun?.labels && r.receipt ? (r as Replay) : null);
type ScrollKit = { gsap: typeof import("gsap").gsap; ScrollTrigger: typeof import("gsap/ScrollTrigger").ScrollTrigger };
/** One day at the pump, step by step, from the saved replay: the plan as it stood at each moment, and who was called. */
export function OneDay({ replay, kit }: { replay: Replay; kit: ScrollKit | null }) {
  const root = useRef<HTMLElement>(null);
  const pinned = useRef<{ start: number; end: number } | null>(null);
  const touched = useRef(false);
  const [step, setStep] = useState(0);

  const { plans, farmers } = useMemo(() => {
    const plans = replay.frames.map((f) => blocks(f.slots));
    const receipts = ran(replay.receipts ?? [], replay.frames.at(-1)!.slots);
    if (receipts.length) plans[plans.length - 1] = receipts; // the evening shows what ran, not what was planned
    return { plans, farmers: [...new Set(replay.frames.flatMap((f) => f.slots.filter((s) => s.farmer).map((s) => s.farmer as string)))] };
  }, [replay]);
  const last = replay.frames.length - 1;

  // On a wide screen the page stands still and scrolling moves the day; elsewhere it plays once when it comes into view.
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    if (kit && window.matchMedia("(min-width: 768px) and (min-height: 620px)").matches) {
      const st = kit.ScrollTrigger.create({
        trigger: el, start: "top top", end: "+=320%", pin: true,
        onRefresh: (s) => { pinned.current = { start: s.start, end: s.end }; },
        onUpdate: (s) => setStep(Math.min(last, Math.floor(s.progress * (last + 1)))),
      });
      return () => { pinned.current = null; st.kill(); };
    }
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let timer: ReturnType<typeof setInterval> | undefined;
    const seen = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting || timer) return;
      timer = setInterval(() => { if (touched.current) clearInterval(timer); else setStep((v) => Math.min(last, v + 1)); }, 3600);
    }, { threshold: 0.6 });
    seen.observe(el);
    return () => { seen.disconnect(); clearInterval(timer); };
  }, [kit, last]);

  const go = (i: number) => {
    touched.current = true;
    const p = pinned.current;
    if (p) window.scrollTo({ top: p.start + ((i + 0.5) / (last + 1)) * (p.end - p.start) });
    else setStep(i);
  };

  const span = (i: number, who: string) => plans[i]?.find((b) => b.key === `${who}-0`);
  const clock = (m: number) => spoken(hhmm(m));
  const till = (i: number, who: string) => { const b = span(i, who); return b ? clock(b.to) : "…"; };
  const [first, ramesh] = farmers;
  // The sentence of the evening and its picture come from the same receipts.
  const machines = Object.keys(MACHINE).flatMap((m) => {
    const its = plans[last].filter((b) => whose(b.key) === m);
    return its.length ? [`the ${MACHINE[m].name.toLowerCase()} ran ${its.map((b) => `${clock(b.from)} to ${clock(b.to)}`).join(" and ")}`] : [];
  });
  const waited = Object.keys(MACHINE).filter((m) => plans.slice(0, last).flat().some((b) => whose(b.key) === m) && !plans[last].some((b) => whose(b.key) === m));
  const call = (at: string) => replay.callbacks.find((c) => Math.abs(min(c.at) - min(at)) <= 10);
  const steps = [
    { tab: "Morning", head: "The plan for the day", text: `${short(first)}'s field is booked. The mill and the cutter get the sun that is left.` },
    { tab: `${short(ramesh)} calls`, head: "Water goes first", text: `He gets ${span(1, ramesh) ? clock(span(1, ramesh)!.from) : "…"} to ${till(1, ramesh)}. The mill gives up its place.` },
    { tab: spoken(replay.frames[2].at), head: "A neighbour is done early", text: `${short(first)}'s field is full, so ${short(ramesh)} can come now. The mill is back in the plan.` },
    { tab: spoken(replay.frames[3].at), head: "A cloud has come", text: `The plan changes before the water stops. ${short(ramesh)} gets until ${till(3, ramesh)}, for the same water and the same price. The mill gives way.` },
    { tab: "Evening", head: "The day as it ran", text: `${short(first)}'s field was full at ${till(last, first)}, ${short(ramesh)}'s at ${till(last, ramesh)}. ${machines.length ? `With the sun that was left ${machines.join(", and ")}.` : "No sun was left for a machine."}${waited.length ? ` The ${waited.map((m) => MACHINE[m].name.toLowerCase()).join(" and the ")} had to wait.` : ""}` },
  ];
  const now = min(replay.frames[step].at);
  const ring = step === 2 || step === 3 ? call(replay.frames[step].at) : undefined;

  const sun = useMemo(() => {
    const s = replay.sun, W = 1200, H = 260, top = Math.max(...s.q90, ...s.actual) * 1.12, idx = s.labels.map((_, i) => i);
    const X = (i: number) => (pct(min(s.labels[i]) + 15) / 100) * W, Y = (v: number) => H - (v / top) * H;
    return {
      W, H,
      band: area<number>().x(X).y0((i) => Y(s.q10[i])).y1((i) => Y(s.q90[i])).curve(curveMonotoneX)(idx) ?? "",
      actual: line<number>().x(X).y((i) => Y(s.actual[i])).curve(curveMonotoneX)(idx) ?? "",
    };
  }, [replay]);

  return (
    <section ref={root} className="day relative z-10 flex flex-col justify-center overflow-hidden px-5 pb-8 pt-20 md:min-h-[100svh] [@media(max-height:720px)]:pt-14 md:px-10" aria-labelledby="t-cloud" data-min={now}>
      <div className="mx-auto w-full max-w-[1240px]">
        <div className="flex flex-col justify-between gap-3 md:flex-row md:items-end md:gap-6">
          <h2 id="t-cloud" className="max-w-[15em] h-page">One pump, one day. The plan moves before the water stops.</h2>
          <div className="flex shrink-0 items-baseline gap-3 md:block md:text-right">
            <div className="num text-[clamp(1.7rem,4.6vw,4rem)] leading-none text-sun-ink">{spoken(replay.frames[step].at)}</div>
            <div className="mt-1 text-[14px] text-mist">{longDate(replay.day)}</div>
          </div>
        </div>

        <div className="relative mt-6" role="img" aria-label={`The plan at ${spoken(replay.frames[step].at)}: ${plans[step].map((b) => `${MACHINE[whose(b.key)]?.name ?? short(whose(b.key))} ${clock(b.from)} to ${clock(b.to)}`).join(", ")}`}>
          <div className="relative h-[15vh] min-h-[96px] md:h-[22vh]">
            <svg viewBox={`0 0 ${sun.W} ${sun.H}`} preserveAspectRatio="none" className="absolute inset-0 h-full w-full" aria-hidden>
              <path d={sun.band} fill="var(--sun)" opacity="0.32" />
            </svg>
            <svg viewBox={`0 0 ${sun.W} ${sun.H}`} preserveAspectRatio="none" className="absolute inset-0 h-full w-full transition-[clip-path] duration-1000 ease-out" style={{ clipPath: `inset(-8px ${100 - pct(now)}% -8px 0)` }} aria-hidden>
              <path d={sun.actual} fill="none" stroke="var(--ink)" strokeWidth="3" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
            </svg>
            <span className="absolute bottom-0 top-[6%] w-px -translate-x-1/2 bg-ink/50 transition-[left] duration-700 after:absolute after:-bottom-0.5 after:left-1/2 after:-translate-x-1/2 after:border-x-[7px] after:border-t-[9px] after:border-x-transparent after:border-t-ink" style={{ left: `${pct(now)}%` }} aria-hidden />
            <div className="absolute top-[8%] transition-[left,opacity] duration-1000 ease-out" style={{ left: `${step < 3 ? pct(min(replay.cloud_at)) - 24 : step === 3 ? pct(min(replay.cloud_at)) : 88}%`, opacity: step === 3 ? 1 : 0 }} aria-hidden>
              <Motif name="cloud" size={150} />
            </div>
          </div>
          <DayBars plans={plans} step={step} farmers={farmers} />
          <DayHours />
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-x-8 gap-y-3">
        <ol className="flex flex-wrap gap-2" aria-label="Steps of the day">
          {steps.map((s, i) => (
            <li key={s.tab}>
              <button onClick={() => go(i)} aria-current={i === step ? "step" : undefined}
                className={`rounded-full border px-3.5 py-1.5 text-[14px] transition-colors ${i === step ? "border-ink bg-ink text-paper" : "border-ink/30 text-fog hover:bg-ink/5"}`}>{s.tab}</button>
            </li>
          ))}
        </ol>
          <p className="order-first flex flex-wrap items-center gap-x-4 gap-y-1 text-[14px] text-mist md:order-none">
            <span><span className="mr-1.5 inline-block h-2.5 w-5 bg-sun/35 align-middle" />sun we expected</span>
            <span><span className="mr-1.5 inline-block w-5 border-t-[3px] border-ink align-middle" />sun that came <SourceTag kind="real" /></span>
            <DayKey plans={plans} />
            <span>farmers are made up <SourceTag kind="simulated" /></span>
          </p>
        </div>

        <div className="mt-5 grid min-h-[210px] content-start gap-5 md:min-h-[132px] md:grid-cols-[1fr_minmax(0,460px)]" aria-live="polite">
          <div>
            <h3 className="h-lead">{steps[step].head}</h3>
            <p className="mt-2 max-w-[54ch] text-[17px] leading-relaxed text-fog">{steps[step].text}</p>
          </div>
          {ring && (
            <div className="self-start rounded-2xl border border-water/50 bg-night-2 px-4 py-3">
              <div className="flex items-center gap-2 text-[14px] text-water-ink"><span className="ring-dot inline-block h-2.5 w-2.5 rounded-full bg-water" aria-hidden />Saathi calls {ring.name}</div>
              <p className="deva mt-1.5 text-[15px] leading-relaxed" lang={ring.language}>{ring.text}</p>
              {ring.text_en && <p className="mt-1 text-[14px] leading-snug text-fog">{ring.text_en}</p>}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
