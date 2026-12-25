"use client";

import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { SourceTag } from "@/components/ui";
import { useApi } from "@/lib/api";
import { spoken } from "@/lib/day";

type Day = { date: string; low: number; mid: number; high: number; seen: number | null };
type Sky = {
  date: string;
  today: boolean;
  water: { low: number; mid: number; high: number };
  good_hours: [string, string] | null;
  days: Day[];
  days_known: number;
  at_least_low: number;
  test: { days: number; of_days?: number; gaps?: string; at_least_low: number; off_by_m3: number; yesterday_off_by_m3: number };
};

const dayName = (iso: string, long = false) =>
  new Date(`${iso}T12:00:00+05:30`).toLocaleDateString("en-GB", { day: "numeric", month: long ? "long" : "short", timeZone: "Asia/Kolkata" });

/** One bar per day from a dim to a bright day, worked out from the forecast of the day before; one dot for the water the sun then gave. */
function Days({ days, known, kept }: { days: Day[]; known: number; kept: number }) {
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(760);
  const still = useReducedMotion();
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const o = new ResizeObserver(([e]) => setW(Math.max(280, Math.round(e.contentRect.width))));
    o.observe(el);
    return () => o.disconnect();
  }, []);
  const H = 300, l = 34, b = 26, t = 18;
  const top = Math.max(200, Math.ceil(Math.max(...days.map((d) => Math.max(d.high, d.seen ?? 0))) / 50) * 50);
  const step = (W - l) / Math.max(days.length, 1);
  const x = (i: number) => l + step * (i + 0.5);
  const y = (v: number) => t + (H - t - b) * (1 - v / top);
  const bar = Math.min(step * 0.62, 18);
  const every = Math.ceil(days.length / Math.max(3, Math.floor((W - l) / 74)));
  return (
    <div ref={box} className="w-full">
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className="block max-w-full" role="img" aria-label={`Last ${days.length} days: on ${kept} of ${known} measured days the sun gave at least the dim-day water the forecast of the day before leads to.`}>
        {[0, 50, 100, 150, 200, 250].filter((v) => v <= top).map((v) => (
          <g key={v}>
            <line x1={l} x2={W} y1={y(v)} y2={y(v)} stroke="var(--soil)" strokeWidth={1} />
            <text x={l - 6} y={y(v) + 4} textAnchor="end" fontSize={12} fill="var(--mist)" className="num">{v}</text>
          </g>
        ))}
        <text x={l + 4} y={t - 5} fontSize={12} fill="var(--mist)">m³ a day</text>
        {days.map((d, i) => {
          const short = d.seen !== null && d.seen < d.low;
          return (
            <g key={d.date}>
              <title>{`${dayName(d.date, true)}: the day before pointed to ${d.low} to ${d.high} m³, ${d.seen === null ? "not measured" : `the sun gave ${d.seen} m³`}`}</title>
              <rect x={x(i) - step / 2} y={t} width={step} height={H - t - b} fill="transparent" />
              <motion.rect
                x={x(i) - bar / 2} width={bar} rx={Math.min(4, bar / 2)} y={y(d.high)} height={Math.max(y(d.low) - y(d.high), 2)} fill="var(--sun)" fillOpacity={0.42}
                initial={still ? false : { opacity: 0 }} whileInView={{ opacity: 1 }} viewport={{ once: true }} transition={{ duration: 0.3, delay: still ? 0 : i * 0.02 }}
              />
              {d.seen !== null && (
                <motion.circle
                  cx={x(i)} cy={y(d.seen)} r={Math.max(3.4, Math.min(5.5, bar * 0.34))} fill={short ? "var(--terra)" : "var(--water-ink)"} stroke="var(--night)" strokeWidth={1.5}
                  initial={still ? false : { opacity: 0 }} whileInView={{ opacity: 1 }} viewport={{ once: true }} transition={{ duration: 0.3, delay: still ? 0 : 0.25 + i * 0.02 }}
                />
              )}
              {(days.length - 1 - i) % every === 0 && <text x={x(i)} y={H - 6} textAnchor={i === days.length - 1 ? "end" : "middle"} fontSize={12} fill="var(--mist)">{dayName(d.date)}</text>}
            </g>
          );
        })}
      </svg>
      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[14px] text-fog">
        <li className="flex items-center gap-2"><span className="h-4 w-2.5 rounded-[3px] bg-sun/45" aria-hidden /> from the forecast of the day before, dim to bright</li>
        <li className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-water-ink" aria-hidden /> what the sun gave</li>
        <li className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-[var(--terra)]" aria-hidden /> less than our dim day</li>
      </ul>
    </div>
  );
}

/** The one part of the page that is not a simulation: today's forecast for Pusa and the last 30 forecasts against the satellite. */
export function TodaySky() {
  const { data: sky } = useApi<Sky>("/api/today", 120_000);
  const here = !!sky?.days?.length;
  useEffect(() => {
    if (here) window.dispatchEvent(new Event("resize")); // the sections below have moved: the scroll animations measure again
  }, [here]);
  if (!sky || !here) return null;
  return (
    <section id="today" className="relative z-10 mx-auto max-w-[1320px] px-5 py-[12vh] md:px-10" aria-labelledby="t-today" data-testid="today">
      <div className="grid items-center gap-x-14 gap-y-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div>
          <p className="flex flex-wrap items-center gap-2 text-[15px] text-mist">{dayName(sky.date, true)}, the sky over Pusa <SourceTag kind="real" /></p>
          <h2 id="t-today" className="h-page mt-3">{sky.today ? "And today?" : "And on a real day?"} About <span className="text-water-ink">{sky.water.mid} m³</span> of water.</h2>
          <p className="mt-5 max-w-[46ch] text-[18px] leading-relaxed text-fog">
            That is what one 5 HP pump can lift with the sun three weather services expect{sky.good_hours && <>, most of it between {spoken(sky.good_hours[0])} and {spoken(sky.good_hours[1])}</>}. Even if the day turns out dim: {sky.water.low} m³.
          </p>
          <p className="mt-4 max-w-[46ch] text-[18px] leading-relaxed text-fog">
            On <b className="font-semibold text-ink">{sky.at_least_low} of the last {sky.days_known} days</b> the sun gave at least the dim-day figure that the forecast of the day before leads to.
          </p>
          <p className="mt-5 max-w-[56ch] text-[14px] leading-relaxed text-mist">
            Worked out from the archived forecasts. Tested on 2026, which it had not seen: {sky.test.days} days of January to November. {sky.test.of_days && sky.test.gaps && <>The other {sky.test.of_days - sky.test.days}, most of them from {sky.test.gaps}, have gaps in the satellite record. </>}Off by {Math.round(sky.test.off_by_m3)} m³ a day; guessing “same as yesterday” is off by {Math.round(sky.test.yesterday_off_by_m3)} m³. Forecasts of ECMWF, GFS and ICON and sunlight seen by satellite, through Open-Meteo; panels and pump are our model.
          </p>
        </div>
        <Days days={sky.days} known={sky.days_known} kept={sky.at_least_low} />
      </div>
    </section>
  );
}
