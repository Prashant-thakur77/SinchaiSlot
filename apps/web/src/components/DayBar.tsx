"use client";

import { area, curveMonotoneX, line } from "d3-shape";
import Link from "next/link";
import { type ReactNode, useCallback, useMemo, useRef, useState } from "react";
import { JoinByPhone } from "@/components/JoinByPhone";
import { postJSON, useApi } from "@/lib/api";
import { AGAIN, CLOUD, longDate } from "@/lib/day";
import { farmerForTheCloud, sayForRamesh, useRameshLine } from "@/lib/ramesh";
import type { Snapshot } from "@/lib/types";

const DAY0 = 6 * 60;
const DAY1 = 18 * 60;
const toMin = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));
const toHHMM = (m: number) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(Math.round(m % 60)).padStart(2, "0")}`;

/** Sky tint for a minute of the day: dawn rose -> noon white-gold -> dusk amber (the app's one light source). */
export function skyAt(min: number, cloud = false): string {
  const t = Math.min(1, Math.max(0, (min - DAY0) / (DAY1 - DAY0)));
  if (cloud && min >= toMin(CLOUD.at) && min < toMin(CLOUD.over)) return "rgba(120,150,160,.22)";
  if (t < 0.18) return "rgba(232,140,120,.20)";
  if (t < 0.7) return "rgba(245,184,61,.16)";
  return "rgba(227,130,40,.24)";
}

/** The simulated day: where its clock stands, and the ways to move it. One instance feeds the bar and the phone menu. */
function useDay() {
  const { data, reload } = useApi<Snapshot>("/api/state", 2000);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const run = useCallback(
    async (fn: () => Promise<unknown>) => {
      setBusy(true);
      setFailed(null);
      try {
        await fn();
      } catch (e) {
        setFailed(e instanceof Error ? e.message : "That did not work. Please try again.");
      } finally {
        setBusy(false);
        reload();
      }
    },
    [reload],
  );
  const goTo = useCallback(
    (m: number) =>
      run(async () => {
        const target = Math.max(DAY0, Math.min(DAY1 - 10, Math.round(m / 10) * 10));
        const now = data?.clock ? toMin(data.clock) : DAY0;
        if (target < now) await postJSON("/api/demo/reset");
        await postJSON("/api/demo/run_to", { hhmm: toHHMM(target) });
      }),
    [data, run],
  );
  /** The cloud always has a farmer to call: a day that is past it starts again, and Ramesh books and pays if nobody has. */
  const toCloud = () =>
    run(async () => {
      sayForRamesh(null);
      const now = data?.clock ?? "06:00";
      if (data?.cloud_applied && now < CLOUD.over) return void window.dispatchEvent(new Event(AGAIN)); // it is here: play it once more
      if (now >= CLOUD.at) await postJSON("/api/demo/reset");
      await farmerForTheCloud();
      await postJSON("/api/demo/run_to", { hhmm: CLOUD.until });
    });
  const play = () => run(() => postJSON("/api/demo/autoplay", { on: !data?.playing, speed: 60 }));
  const reset = () => run(() => { sayForRamesh(null); return postJSON("/api/demo/reset"); });
  return { data, busy, failed, goTo, toCloud, play, reset, now: data?.clock ? toMin(data.clock) : DAY0 };
}
type Day = ReturnType<typeof useDay>;

/** The whole day as one strip: the forecast band, the sun that came, and a disc at the present minute. Click or use the arrow keys to move the clock. */
function DayStrip({ day }: { day: Day }) {
  const { data, busy, goTo } = day;
  const [hover, setHover] = useState<number | null>(null);
  const track = useRef<HTMLDivElement>(null);

  const W = 1000;
  const H = 40;
  const geo = useMemo(() => {
    const f = data?.forecast;
    if (!f) return null;
    const n = f.labels.length;
    const max = Math.max(0.1, ...f.q90, ...f.actual) * 1.08;
    const X = (i: number) => ((i + 0.5) / n) * W;
    const Y = (v: number) => H - (v / max) * (H - 4);
    const idx = f.labels.map((_, i) => i);
    const now = toMin(data.clock);
    const kNow = Math.max(0, Math.min(n - 1, Math.floor((now - DAY0) / 30)));
    const band = area<number>().x(X).y0((i) => Y(f.q10[i])).y1((i) => Y(f.q90[i])).curve(curveMonotoneX)(idx) ?? "";
    const actual = line<number>().x(X).y((i) => Y(f.actual[i])).curve(curveMonotoneX)(idx.slice(0, kNow + 1)) ?? "";
    const x = ((now - DAY0) / (DAY1 - DAY0)) * W;
    const frac = (now - DAY0) / 30 - 0.5;
    const i0 = Math.max(0, Math.min(n - 1, Math.floor(frac)));
    const i1 = Math.min(n - 1, i0 + 1);
    const v = f.actual[i0] + (f.actual[i1] - f.actual[i0]) * Math.max(0, Math.min(1, frac - i0));
    return { band, actual, x, y: Y(Math.max(0, v)), now, kw: v };
  }, [data]);

  const minAt = (clientX: number) => {
    const r = track.current?.getBoundingClientRect();
    if (!r) return DAY0;
    return DAY0 + ((clientX - r.left) / r.width) * (DAY1 - DAY0);
  };
  const now = geo?.now ?? DAY0;

  return (
    <div>
          <div
            ref={track}
            role="slider"
            tabIndex={0}
            aria-label="Simulated time of day"
            aria-valuemin={DAY0}
            aria-valuemax={DAY1}
            aria-valuenow={now}
            aria-valuetext={data?.clock ?? ""}
            aria-disabled={busy}
            className="relative h-10 cursor-pointer rounded-md outline-none focus-visible:ring-2 focus-visible:ring-sun"
            onClick={(e) => !busy && goTo(minAt(e.clientX))}
            onMouseMove={(e) => setHover(minAt(e.clientX))}
            onMouseLeave={() => setHover(null)}
            onKeyDown={(e) => {
              if (busy) return;
              if (e.key === "ArrowRight") goTo(now + 30);
              if (e.key === "ArrowLeft") goTo(now - 30);
              if (e.key === "Home") goTo(DAY0);
            }}
          >
            <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible" aria-hidden>
              {[8, 10, 12, 14, 16].map((h) => {
                const x = ((h * 60 - DAY0) / (DAY1 - DAY0)) * W;
                return <line key={h} x1={x} x2={x} y1={0} y2={H} stroke="var(--soil)" strokeWidth={1} vectorEffect="non-scaling-stroke" />;
              })}
              {geo && <path d={geo.band} fill="var(--sun)" opacity={0.28} />}
              {geo && <path d={geo.actual} fill="none" stroke="var(--ink)" strokeWidth={1.6} vectorEffect="non-scaling-stroke" />}
              {geo && <line x1={geo.x} x2={geo.x} y1={0} y2={H} stroke="var(--sun)" strokeWidth={1} vectorEffect="non-scaling-stroke" />}
            </svg>
            {geo && (
              <span className="pointer-events-none absolute h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-sun ring-2 ring-ink transition-[left,top] duration-500 ease-[cubic-bezier(.2,.7,.1,1)]"
                style={{ left: `${(geo.x / W) * 100}%`, top: `${(geo.y / H) * 100}%` }} aria-hidden />
            )}
            {hover !== null && (
              <span className="num pointer-events-none absolute -top-0.5 -translate-x-1/2 rounded bg-night px-1 text-[14px] text-fog" style={{ left: `${((hover - DAY0) / (DAY1 - DAY0)) * 100}%` }}>
                {toHHMM(Math.round(hover / 10) * 10)}
              </span>
            )}
          </div>
          <div className="num mt-0.5 flex justify-between text-[14px] text-mist" aria-hidden>
            {["06", "08", "10", "12", "14", "16", "18"].map((h) => <span key={h}>{h}</span>)}
          </div>
    </div>
  );
}

const PILL = "min-h-9 rounded-full border px-3.5 text-[14px] disabled:opacity-60";

function DayButtons({ day, onDone }: { day: Day; onDone?: () => void }) {
  const { data, busy, play, toCloud, reset } = day;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <button disabled={busy} onClick={() => { void play(); onDone?.(); }} className={`${PILL} border-soil text-fog hover:bg-night-2`}>{data?.playing ? "Pause" : "Play"}</button>
      <button disabled={busy} onClick={() => { void toCloud(); onDone?.(); }} className={`${PILL} border-water-deep/60 text-water-ink hover:bg-water/10`}>Go to the cloud</button>
      <button disabled={busy} onClick={() => { void reset(); onDone?.(); }} className={`${PILL} border-soil text-mist hover:bg-night-2`}>Reset</button>
      <JoinByPhone />
    </div>
  );
}

/** The top of every page: on a wide screen the day and its buttons, on a phone one slim line with the way home and the menu. */
export function DayBar({ menu, title }: { menu: ReactNode; title: ReactNode }) {
  const day = useDay();
  const { data, now, failed } = day;
  const forRamesh = useRameshLine();
  const sheet = useRef<HTMLDialogElement>(null);
  const close = () => sheet.current?.close();
  return (
    <header className="sticky top-0 z-10 border-b border-soil bg-night/92 backdrop-blur">
      <div className="pointer-events-none absolute inset-0 transition-[background] duration-700" style={{ background: `linear-gradient(90deg, transparent, ${skyAt(now, data?.cloud_applied)} ${((now - DAY0) / (DAY1 - DAY0)) * 100}%, transparent)` }} aria-hidden />

      <div className="relative flex h-14 items-center gap-3 px-3 md:hidden">
        <Link href="/" aria-label="SinchaiSlot, home" className="flex h-11 items-center gap-2 pl-1">{title}</Link>
        <span className="num ml-auto text-[18px] font-medium text-sun-ink" aria-live="polite">{data?.clock ?? "--:--"}</span>
        <button onClick={() => sheet.current?.showModal()} aria-haspopup="dialog" className="min-h-10 rounded-full border border-ink/40 px-4 text-[15px]">Menu</button>
      </div>
      <dialog ref={sheet} aria-label="Menu" onClick={(e) => e.target === e.currentTarget && close()} className="m-0 max-h-none w-full max-w-none bg-transparent p-0 text-ink backdrop:bg-ink/40 md:hidden">
        <div className="max-h-[92dvh] overflow-y-auto rounded-b-[20px] border-b border-soil bg-night px-4 pb-6 pt-3">
          <div className="flex items-center justify-between">
            <span className="text-[15px] text-mist">The day in the village: <span className="num text-sun-ink">{data?.clock ?? "--:--"}</span></span>
            <button onClick={close} className="min-h-10 rounded-full border border-ink/40 px-4 text-[15px]">Close</button>
          </div>
          <div className="mt-3"><DayStrip day={day} /></div>
          <div className="mt-3"><DayButtons day={day} onDone={close} /></div>
          <nav aria-label="Main (phone)" onClick={close} className="mt-5 border-t border-soil pt-4">{menu}</nav>
        </div>
      </dialog>

      <div className="relative hidden flex-wrap items-center gap-x-4 gap-y-2 px-8 py-2 md:flex">
        <div className="num flex items-baseline gap-2 text-fog">
          <span className="text-[28px] font-medium leading-none text-sun-ink" aria-live="polite">{data?.clock ?? "--:--"}</span>
          <span className="text-[14px] text-mist">{data?.day ? longDate(data.day) : ""} · real sun</span>
        </div>
        <div className="min-w-[260px] flex-1"><DayStrip day={day} /></div>
        <DayButtons day={day} />
      </div>
      {forRamesh && <p role="status" className="relative bg-water/20 px-4 py-1.5 text-[15px] md:px-8">{forRamesh}</p>}
      {failed && <p role="alert" className="relative px-4 pb-2 text-[14px] text-fault md:px-8">{failed}</p>}
    </header>
  );
}
