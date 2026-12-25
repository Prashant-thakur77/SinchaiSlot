"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArtDefs, Cloud, FarmerWithPhone, Panel3, PumpHead, SunFace, Wheat } from "@/components/Art";
import { DayBars, DayHours, DayKey } from "@/components/DayBars";
import { spoken } from "@/lib/day";
import { blocks, hhmm, MACHINE, min, pct, short, whose } from "@/lib/plan";
import { calm } from "@/lib/screen";
import type { Cloud as Story } from "@/lib/story";

type Beat = { at: number; plan: number; now: string; cloud?: boolean; asleep?: boolean; rings?: boolean; lit: number };

/** What happens when, in about ten seconds: the promise, the neighbour who is done early, the cloud, the new plan, the call. */
function beatsOf(s: Story): Beat[] {
  const n = s.plans.length, cloud = s.plans.findIndex((p) => p.at === s.at), forward = cloud > 1;
  const out: Beat[] = [{ at: 0, plan: 0, now: "06:00", lit: 0 }];
  let t = 1600;
  if (forward) { out.push({ at: t, plan: 1, now: s.plans[1].at, lit: 1 }); t += 2400; }
  const before = { plan: Math.max(0, cloud - 1), now: s.at, cloud: true, lit: forward ? 1 : 0 };
  out.push({ at: t, ...before });
  out.push({ at: t + 2300, ...before, asleep: true });
  out.push({ at: t + 3000, ...before, plan: Math.max(0, cloud), asleep: true });
  out.push({ at: t + 4400, ...before, plan: Math.max(0, cloud), asleep: true, rings: true, lit: forward ? 2 : 1 });
  if (cloud >= 0 && n - 1 > cloud) out.push({ at: t + 6800, plan: n - 1, now: s.plans[n - 1].at, cloud: true, asleep: true, rings: true, lit: 99 });
  return out;
}

/** The cloud of the day as one painted picture that moves: sun, cloud, the plan sliding, a phone that rings. */
export function CloudScene({ story, play, waiting, quiet }: { story: Story; play: number; waiting: boolean; quiet: string }) {
  const beats = useMemo(() => beatsOf(story), [story]);
  const last = beats.length - 1;
  const [i, setI] = useState<number | null>(waiting ? 0 : null); // null: the end picture, also when the day goes on
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const run = useCallback(() => {
    timers.current.forEach(clearTimeout);
    if (calm()) { setI(null); return; }
    setI(0);
    timers.current = beats.slice(1).map((b, k) => setTimeout(() => setI(k + 1 === last ? null : k + 1), b.at));
  }, [beats, last]);
  const latest = useRef(run);
  useEffect(() => { latest.current = run; }, [run]);
  const seen = useRef(play); // a scene that comes back after the clock has moved shows its end and does not play again
  useEffect(() => {
    if (play === seen.current) return;
    seen.current = play;
    const t = setTimeout(() => latest.current(), 30);
    return () => clearTimeout(t);
  }, [play]);
  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  const b = beats[Math.min(i ?? last, last)];
  const plans = useMemo(() => story.plans.map((p) => blocks(p.slots)), [story]);
  const farmers = useMemo(() => [...new Set(plans.flat().map((x) => whose(x.key)).filter((w) => !MACHINE[w]))], [plans]);
  const told = story.told;
  const end = plans.at(-1) ?? [];
  const screen = told?.until ? ["now until", spoken(told.until)] : ["not", "today"];

  return (
    <div>
      <div role="img" aria-label={`A cloud covers the sun at ${spoken(story.at)}. The plan is now: ${end.map((x) => `${MACHINE[whose(x.key)]?.name ?? short(whose(x.key))} ${spoken(hhmm(x.from))}`).join(", ")}.${told ? ` Saathi calls ${told.name}.` : ""}`}>
        <div className="relative h-[200px] overflow-hidden rounded-t-[17px] bg-[linear-gradient(#f9dc9b,#fdf1cf)] md:h-[262px]" data-done={i === null}>
          <div className="absolute inset-0 bg-[linear-gradient(#a9bcbd,#dfe3d8)] transition-opacity" style={{ opacity: b.cloud ? 1 : 0, transitionDuration: b.cloud ? "2200ms" : "0ms" }} />
          {/* sun */}
          <svg viewBox="-120 -120 240 240" className="absolute left-[27%] top-[4px] w-[150px] -translate-x-1/2 overflow-visible transition-[filter] duration-[2000ms] md:left-[43%] md:top-[6px] md:w-[210px]" style={{ filter: b.asleep ? "saturate(.72) brightness(.96)" : undefined }}>
            <SunFace asleep={b.asleep} />
          </svg>
          {/* fields */}
          <svg viewBox="0 0 1200 130" preserveAspectRatio="xMidYMax slice" className="absolute inset-x-0 bottom-0 h-[74px] w-full md:h-[130px]">
            <ArtDefs />
            <path d="M-20 70 Q180 36 460 58 T900 52 T1220 48 V140 H-20Z" fill="var(--field)" stroke="var(--ink)" strokeWidth="5" />
            <path d="M-20 70 Q180 36 460 58 T900 52 T1220 48 V140 H-20Z" fill="url(#h-ink2)" stroke="var(--night)" strokeWidth="2" />
            <path d="M-20 104 Q220 82 520 100 T1220 92 V140 H-20Z" fill="var(--wheatfield)" stroke="var(--ink)" strokeWidth="4" />
            <path d="M-20 104 Q220 82 520 100 T1220 92 V140 H-20Z" fill="url(#h-v)" stroke="var(--night)" strokeWidth="1.6" />
            <g transform="translate(120 34) scale(.72)"><Panel3 /></g>
            <g transform="translate(258 62) scale(.7)"><PumpHead /></g>
            {[...Array(12)].map((_, k) => <g key={k} transform={`translate(${392 + k * 36} ${84 + ((k * 37) % 12)}) scale(.6)`}><g className="art-sway" style={{ animationDelay: `${-k * 0.37}s` }}><Wheat /></g></g>)}
          </svg>
          {/* cloud and its shadow on the fields */}
          <div className="absolute inset-0 transition-transform ease-[cubic-bezier(.3,.2,.3,1)]" style={{ transform: b.cloud ? "none" : "translateX(-90%)", transitionDuration: b.cloud ? "2600ms" : "0ms" }}>
            <svg viewBox="0 0 400 70" className="absolute bottom-[2px] left-[29%] w-[230px] -translate-x-1/2 md:left-[44.5%] md:w-[400px]">
              <ellipse cx="200" cy="35" rx="198" ry="34" fill="var(--ink)" opacity=".16" /><ellipse cx="200" cy="35" rx="198" ry="34" fill="url(#h-ink)" />
            </svg>
            <svg viewBox="-96 -68 192 96" className="absolute left-[29%] top-[74px] w-[176px] -translate-x-1/2 overflow-visible md:left-[44.5%] md:top-[104px] md:w-[262px]">
              <ArtDefs /><Cloud rain={false} />
            </svg>
          </div>
          {/* the farmer, and the phone that rings */}
          {told && (
            <svg viewBox="-24 10 364 290" className="absolute bottom-[-3px] right-[2%] w-[186px] overflow-visible transition-transform duration-[620ms] ease-[cubic-bezier(.2,.7,.1,1)] md:right-[7%] md:w-[306px]" style={{ transform: b.rings ? "none" : "translateY(108%)" }}>
              <ArtDefs /><FarmerWithPhone lines={screen} ringing={!!b.rings} />
            </svg>
          )}
        </div>
        <div className="relative border-t-[3px] border-ink bg-night-2 px-3 pb-1 pt-2.5 md:px-5">
          <div className="relative">
            <DayBars plans={plans} step={b.plan} farmers={farmers} className="h-[52px] md:h-[62px]" />
            <span className="absolute -top-2.5 z-[3] h-[18px] w-[3px] -translate-x-1/2 bg-ink transition-[left] duration-[1100ms] ease-[cubic-bezier(.65,0,.35,1)]" style={{ left: `${pct(min(b.now))}%` }}>
              <span className="absolute -top-1 left-1/2 -translate-x-1/2 border-x-[7px] border-t-[9px] border-x-transparent border-t-ink" />
            </span>
          </div>
          <DayHours />
        </div>
      </div>
      <p className="border-t border-soil px-4 pt-3 text-[17px] leading-snug md:px-5 md:text-[19px]" data-testid="cloud-line">
        {told ? (
          <>
            <b className="font-semibold">{short(told.name)}:</b>{" "}
            {told.parts.map((t, k) => (
              <span key={t} className={`transition-opacity duration-500 ${b.lit >= k ? "" : "opacity-35"} ${k === told.parts.length - 1 ? "font-semibold text-water-ink" : ""}`}>
                {k > 0 && <span aria-hidden className="mx-1.5 text-mist">→</span>}{t}
              </span>
            ))}
          </>
        ) : quiet}
      </p>
      <p className="flex flex-wrap gap-x-4 gap-y-1 px-4 pt-1.5 text-[14px] text-mist md:px-5"><DayKey plans={plans} /></p>
    </div>
  );
}
