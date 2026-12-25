"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { Border, Motif, VillageScene } from "@/components/Art";
import { CompareTable } from "@/components/Evidence";
import { OneDay, type Replay, whole } from "@/components/OneDay";
import { OwnPhone } from "@/components/OwnPhone";
import { PumpHouse } from "@/components/PumpHouse";
import { Receipt } from "@/components/Receipt";
import { AwayNote } from "@/components/Safety";
import { Mark, NAV } from "@/components/Shell";
import { TodaySky } from "@/components/TodaySky";
import { SourceTag } from "@/components/ui";
import { fmt, getJSON, useCanon } from "@/lib/api";
import { longDate, plain } from "@/lib/day";
import type { LedgerRow } from "@/lib/types";

type Motion = { gsap: typeof import("gsap").gsap; ScrollTrigger: typeof import("gsap/ScrollTrigger").ScrollTrigger; Lenis: typeof import("lenis").default };

/** Animation libraries load after the page is painted and interactive; the content never waits on them. */
async function loadMotion(): Promise<Motion> {
  const [g, st, l] = await Promise.all([import("gsap"), import("gsap/ScrollTrigger"), import("lenis")]);
  g.gsap.registerPlugin(st.ScrollTrigger);
  return { gsap: g.gsap, ScrollTrigger: st.ScrollTrigger, Lenis: l.default };
}

type Story = {
  day: string;
  offer: { mai: string; en: string; greet: string; numbers?: { price_rs?: number } } | null;
  receipt: LedgerRow | null;
  replay: Replay | null;
};
/** What is known when the site is built. */
export type Start = { story: Story; idle: number; onContract: number; beside: number[]; dieselPerHour: number; dieselPerM3: number; buyers: number };

export function Home({ start }: { start: Start }) {
  const root = useRef<HTMLDivElement>(null);
  const canon = useCanon();
  const nums = canon?.numbers;
  const [story, setStory] = useState<Story>(start.story);
  const replay = useMemo(() => whole(story.replay), [story]);
  const receipt = replay?.receipt ?? story.receipt ?? null;
  const told = story.offer?.numbers?.price_rs ?? null; // the price in the offer; the receipt bills what the meter counted
  const [motion, setMotion] = useState<Motion | null>(null);
  const skyRef = useRef<HTMLDivElement>(null);
  const sunRef = useRef<SVGCircleElement>(null);
  const hudRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let live = true;
    loadMotion().then((m) => live && setMotion(m)).catch(() => {});
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    // The same story again changes nothing on the page, so that the scene does not start over while it is read.
    const take = (s: Story) => { if (s?.day) setStory((was) => (JSON.stringify([was.offer, was.replay]) === JSON.stringify([s.offer, s.replay]) ? was : s)); };
    getJSON<Story>("/api/story").then(take).catch(() => {});
  }, []);

  // Smooth scroll (off for reduced motion), driven by GSAP's ticker so ScrollTrigger stays in sync.
  useEffect(() => {
    if (!motion) return;
    const { gsap, ScrollTrigger, Lenis } = motion;
    const lenis = new Lenis({ lerp: 0.09 });
    lenis.on("scroll", ScrollTrigger.update);
    const raf = (t: number) => lenis.raf(t * 1000);
    gsap.ticker.add(raf);
    gsap.ticker.lagSmoothing(0);
    return () => {
      gsap.ticker.remove(raf);
      lenis.destroy();
    };
  }, [motion]);

  useEffect(() => {
    if (!motion) return;
    const { gsap } = motion;
    const ctx = gsap.context(() => {
      const mm = gsap.matchMedia();
      // The whole page is one day: scroll position is the clock; the sky and the sun follow it.
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.to(".scene-sun", { y: 40, ease: "none", scrollTrigger: { trigger: ".hero", start: "top top", end: "bottom top", scrub: true } });
        let progress = 0;
        motion.ScrollTrigger.create({ start: 0, end: "max", onUpdate: (self) => { progress = self.progress; } });
        // Repaint every frame: the pinned chapter's clock eases after the scroll, and the nav clock reads it.
        const tick = () => paintSky(progress, skyRef.current, sunRef.current, hudRef.current);
        gsap.ticker.add(tick);
        tick();
        return () => gsap.ticker.remove(tick);
      });
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        // Hero: the sun rises as you start scrolling; the wordmark settles.
        // 06:00 statement fills word by word.
        gsap.fromTo(".fill-word", { color: "#8a7d5c" }, { color: "#2b2a1b", stagger: 0.08, ease: "none", scrollTrigger: { trigger: ".problem", start: "top 70%", end: "bottom 60%", scrub: true } });
        // The beam: a wedge of morning sun sweeps across and becomes the gold chapter.
        gsap.fromTo(
          ".beam",
          { clipPath: "polygon(0% 0%, 0% 0%, 0% 0%)" },
          { clipPath: "polygon(0% 0%, 260% 0%, 0% 260%)", ease: "none", scrollTrigger: { trigger: ".beam-wrap", start: "top 85%", end: "top 15%", scrub: true } },
        );
        gsap.from(".phone-card", { y: 80, rotate: -4, opacity: 0, duration: 1.1, ease: "expo.out", scrollTrigger: { trigger: ".beam-wrap", start: "top 40%" } });
        // Receipt prints at dusk.
        gsap.fromTo(".receipt-slot", { clipPath: "inset(0 0 100% 0)" }, { clipPath: "inset(0 0 0% 0)", ease: "power2.out", scrollTrigger: { trigger: ".dusk", start: "top 60%", end: "top 10%", scrub: true } });
        // Proof numbers count up once.
        gsap.utils.toArray<HTMLElement>(".count").forEach((el) => {
          const to = Number(el.dataset.to);
          const dec = Number(el.dataset.dec ?? 0);
          if (!Number.isFinite(to)) return;
          const o = { v: 0 };
          gsap.to(o, { v: to, duration: 1.4, ease: "power3.out", scrollTrigger: { trigger: el, start: "top 85%", once: true }, onUpdate: () => { el.textContent = o.v.toLocaleString("en-IN", { maximumFractionDigits: dec, minimumFractionDigits: dec }); } });
        });
      });
    }, root);
    // A link to one part of the page lands there, also after the day in the middle has taken its room.
    const to = window.location.hash && document.getElementById(window.location.hash.slice(1));
    if (to) requestAnimationFrame(() => { motion.ScrollTrigger.refresh(); to.scrollIntoView(); });
    return () => ctx.revert();
  }, [motion, story]);


  return (
    <div ref={root} className="relative overflow-x-clip bg-night text-ink">
      <div ref={skyRef} className="pointer-events-none fixed inset-0 z-0" aria-hidden />

      <a href="#story" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-sun focus:px-3 focus:py-1 focus:text-ink">Skip to the story</a>
      <header className="fixed inset-x-0 top-0 z-30 border-b border-soil/60 bg-night/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1320px] items-center justify-between gap-3 px-5 py-3 max-sm:px-4 md:px-10">
        <Link href="/" className="flex items-center gap-2 text-ink max-sm:gap-1.5"><Mark /> <span className="font-display text-[22px]">SinchaiSlot</span></Link>
        <div ref={hudRef} className="num pointer-events-none hidden items-center gap-3 text-[14px] text-mist lg:motion-safe:flex" aria-hidden>
        <svg width="64" height="26" viewBox="0 0 64 26" className="overflow-visible">
          <path d="M4 24 Q32 -8 60 24" fill="none" stroke="var(--soil)" strokeWidth="1.5" strokeDasharray="2 3" />
          <line x1="0" x2="64" y1="24" y2="24" stroke="var(--soil)" strokeWidth="1" />
          <circle ref={sunRef} cx="4" cy="24" r="4.5" fill="var(--sun)" />
        </svg>
        <span data-hud="clock" className="text-[15px] text-sun-ink">5:30 am</span><span>{longDate(story.day)}</span>
      </div>
        <nav aria-label="On this page" className="flex items-center gap-5 text-[15px] text-ink">
          <a href="#proof" className="hidden hover:underline sm:inline">Proof</a>
          <a href="#schneider" className="hidden hover:underline sm:inline">Schneider inside</a>
          <Link href="/twin?live=1" className="whitespace-nowrap rounded-full border border-ink/70 px-4 py-1.5 max-sm:px-3 hover:bg-ink hover:text-paper">Today in the village</Link>
        </nav>
        </div>
      </header>

      <AwayNote className="away-note z-10 mt-[62px]" />
      {/* HERO */}
      <section className="hero relative z-10 flex min-h-[100svh] flex-col overflow-hidden bg-gradient-to-b from-[#f9dfa8] via-night to-night" aria-label="Introduction">
        <div className="relative z-10 mx-auto w-full max-w-[1320px] px-5 pt-28 max-md:[.away-note+section_&]:pt-10 md:px-10 md:pt-[max(5.2rem,14vh)]">
          <h1 className="max-w-[10.6em] h-hero">
            Ride-sharing for solar pumps.
          </h1>
          <p className="mt-3 max-w-[17em] h-lead text-water-ink">It says yes only when the sun can finish your field.</p>
          <p className="mt-4 max-w-[47ch] text-[18px] leading-relaxed text-fog md:text-[20px]">
            A farmers&apos; group in Bihar had a solar pump. In a whole year it ran {start.idle} hours; {inWords(start.beside.length)} pumps of the same size around it ran {Math.min(...start.beside)} to {Math.max(...start.beside)}.
            With SinchaiSlot farmers book its water by missed call. Whoever hears no hears it at once, while there is still time to ask another pump.
          </p>
          <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-3">
            <Link href="/judge" className="rounded-full bg-ink px-7 py-3.5 text-[17px] font-medium text-paper hover:bg-fog">Take the 90-second tour</Link>
            <a href="#story" className="py-3 text-[16px] underline underline-offset-4 hover:text-fog">Follow one day</a>
          </div>
        </div>
        <VillageScene className="mt-6 h-[46svh] w-full flex-1 md:absolute md:inset-x-0 md:bottom-0 md:mt-0 md:h-[74svh]" />
      </section>
      <Border className="relative z-10" id="bd-hero" />

      {/* DAWN: THE PROBLEM */}
      <section id="story" className="problem relative z-10 mx-auto max-w-[1320px] px-5 py-[15vh] md:px-10" aria-labelledby="t-problem">
        <Clock t="5:30 am" label="Dawn, Samastipur" />
        <h2 id="t-problem" className="mt-8 max-w-5xl h-chapter ">
          {`Ramesh rents six kattha of wheat. Fifty metres away a solar pump will stand still at noon, and he will hire a diesel pump at ₹${start.dieselPerHour} an hour.`
            .split(" ")
            .map((w, i) => <span key={i} className="fill-word">{w} </span>)}
        </h2>
        <div className="mt-10 grid max-w-4xl gap-6 text-[15px] text-fog sm:grid-cols-3">
          <p>
            <span className="num text-2xl text-fog">{Math.round(start.buyers * 100)}%</span><br />of Bihar&apos;s farmers bought their irrigation water in the 2019 national survey <SourceTag kind="published" />
          </p>
          <p>
            <span className="num text-2xl text-fog">about ₹{start.dieselPerM3.toFixed(0)}</span><br />for a cubic metre of diesel water: our estimate from the ₹{start.dieselPerHour} an hour paid in Chakhaji, Samastipur <SourceTag kind="published" />
          </p>
          <p>
            <span className="num text-2xl text-fog">{start.onContract} h</span><br />is what the group&apos;s pump ran the year after its {start.idle}, once one farmer had it on contract. The pump was sound; it needed somebody to run it <SourceTag kind="published" />
          </p>
        </div>
      </section>

      {/* 6:00 THE CALL */}
      <section className="beam-wrap relative z-10 min-h-[80vh]" aria-labelledby="t-book">
        <div className="beam absolute inset-0 bg-[#f3c469]" style={{ clipPath: "polygon(0% 0%, 100% 0%, 100% 100%, 0% 100%)" }} aria-hidden />
        <div className="relative mx-auto grid max-w-[1320px] items-center gap-10 px-5 py-[12vh] text-ink md:grid-cols-[1.1fr_0.9fr] md:px-10">
          <div>
            <Motif name="parrot" size={120} />
            <div className="mt-6"><Clock t="6:00 am" label="Ramesh gives a missed call" dark /></div>
            <h2 id="t-book" className="mt-8 h-chapter ">
              The call is free. Saathi calls back in Maithili, already knowing what his wheat needs.
            </h2>
            <p className="mt-6 max-w-xl text-[16px] leading-relaxed">
              He hears a time, and one price for his field{told ? `: ${fmt.rs(told)}` : ""}. He gets a yes only if the sun can
              finish the field before the crop needs the water. If it cannot, he hears no at once, while there is still time to hire a pump.
              Nothing is booked until he says yes.
            </p>
          </div>
          <div className="phone-card mx-auto w-full max-w-sm rounded-[28px] border-2 border-ink bg-paper p-5 text-ink shadow-[8px_8px_0_rgba(43,42,27,.16)]">
            <div className="flex items-center justify-between text-[14px] text-mist"><span>Saathi · callback</span><span className="num">{longDate(story.day)}</span></div>
            <p className="deva mt-4 text-[17px] leading-relaxed" lang="mai">{story.offer && `${story.offer.greet} ${story.offer.mai}`}</p>
            <p className="mt-4 border-t border-ink/15 pt-3 text-[14px] leading-relaxed text-fog">{story.offer && plain(story.offer.en)}</p>
            <div className="mt-4 flex gap-2 text-[14px]">
              <span className="rounded-full bg-sun px-3 py-1 font-medium text-ink">1 · हँ</span>
              <span className="rounded-full border border-ink/30 px-3 py-1">2 · नै</span>
            </div>
            <p className="mt-3 text-[14px] text-mist">The planner worked this offer out. The voice is shown as text.</p>
          </div>
        </div>
      </section>

      {/* ONE DAY (signature) */}
      {replay && <OneDay replay={replay} kit={motion} />}

      {/* 18:00 DUSK RECEIPT */}
      <section className="dusk relative z-10 py-[12vh]" aria-labelledby="t-receipt">
        <div className="mx-auto grid max-w-[1320px] items-center gap-12 px-5 md:grid-cols-2 md:px-10">
          <div>
            <Motif name="fish" size={120} />
            <div className="mt-6"><Clock t="6:00 pm" label="The day ends and the books close" /></div>
            <h2 id="t-receipt" className="mt-8 h-chapter ">
              Every booking leaves a receipt a funder can pay against.
            </h2>
            <p className="mt-6 max-w-xl text-[17px] leading-relaxed text-fog">
              Water, energy, the diesel not burned and the CO₂ not released, counted at the pump and sealed to the receipt before it. Change one later and the check
              names the receipt and what it used to say. A bank can read them, and so can a programme that pays for diesel saved.
            </p>
            {told && receipt && Math.round(receipt.amount_rs) < Math.round(told) && (
              <p className="mt-4 max-w-xl text-[17px] leading-relaxed text-fog">
                Ramesh was told {fmt.rs(told)}. The meter counted {fmt.n(receipt.m3, 1)} m³, so he pays {fmt.rs(receipt.amount_rs)}.
              </p>
            )}
          </div>
          <div className="receipt-slot mx-auto w-full max-w-sm">{receipt && <Receipt r={receipt} />}</div>
        </div>
      </section>

      {/* THE VISITOR'S OWN PHONE */}
      <OwnPhone className="relative z-10 mx-auto max-w-[1320px] px-5 py-[12vh] md:px-10" />

      {/* TODAY, FOR REAL */}
      <TodaySky />

      {/* PROOF */}
      <section id="proof" className="relative z-10 mx-auto max-w-[1320px] px-5 py-[14vh] md:px-10" aria-labelledby="t-proof">
        <h2 id="t-proof" className="h-chapter ">The same pump, run three ways</h2>
        <p className="mt-4 max-w-[62ch] text-[17px] leading-relaxed text-fog">
          {nums ? `Simulated: ${nums.sim_scale.text}. The middle year is shown.` : "Loading the measurements…"} <SourceTag kind="simulated" />
        </p>
        {canon && <div className="mt-10"><CompareTable canon={canon} big /></div>}
        {nums && (
          <div className="mt-12 max-w-[68ch] border-l-2 border-sun/60 pl-5">
            <h3 className="h-lead">Tested on real pumps before anything was claimed</h3>
            <p className="mt-2 text-[17px] leading-relaxed text-fog">
              The simulation first had to reproduce the {nums.field_check.text}. <Link href="/lab#limits" className="underline underline-offset-4">What it does not show</Link>
            </p>
          </div>
        )}
        <Link href="/lab" className="mt-10 inline-block rounded-full border border-fog/40 px-5 py-2.5 text-[14px] hover:bg-ink/5">See how it was measured</Link>
      </section>

      <Border className="relative z-10" id="bd-se" />
      {/* SCHNEIDER */}
      <section id="schneider" className="relative z-10 bg-night-2" aria-labelledby="t-se">
        <div className="mx-auto max-w-[1320px] px-5 py-[12vh] md:px-10">
          <h2 id="t-se" className="h-chapter ">
            Built on the <span className="text-se-ink">Altivar Solar</span> drive. Ready for the pumps already in the field.
          </h2>
          <ol className="relative mt-12 grid gap-10 md:grid-cols-3 md:gap-0">
            <div className="absolute left-[7px] top-2 bottom-2 w-[2px] bg-gradient-to-b from-se via-sun to-water md:left-0 md:right-0 md:top-[7px] md:bottom-auto md:h-[2px] md:w-auto md:bg-gradient-to-r" aria-hidden />
            {[
              ["Connected product", "Altivar Solar ATV320", "Runs the motor and says what is wrong when it stops. Its speed checks the water meter. The pump, the mill and the cutter each have their own settings in the drive, and only one can be switched on.", "bg-se"],
              ["Edge control", "The box", "A small computer beside the drive. It keeps the paid plan when the network fails, checks the farmer's code, counts the water and stops a dry pump. It also works beside another maker's controller, and that is step one: " + (nums?.first_kit?.text ?? "a relay and two meters") + ".", "bg-sun"],
              ["Apps and analytics", "Planner, phone and receipts", "The plan from the sun forecast, the voice on the farmer's phone, the groundwater limit, and a receipt for every run.", "bg-water"],
            ].map(([layer, name, text, dot]) => (
              <li key={layer} className="relative pl-8 md:pl-0 md:pr-10 md:pt-8">
                <span className={`absolute left-0 top-0 h-4 w-4 rounded-full ring-4 ring-night-2 ${dot}`} aria-hidden />
                <div className="text-[14px] text-mist">{layer}</div>
                <div className="mt-1 h-lead">{name}</div>
                <p className="mt-3 max-w-sm text-[16px] leading-relaxed text-fog">{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <PumpHouse />

      <footer className="relative z-10 border-t-[5px] border-ink bg-night"><div className="mx-auto max-w-[1320px] px-5 py-12 md:px-10">
        <ul className="flex flex-wrap gap-x-6 gap-y-1 text-[15px] text-fog">
          {NAV.map((n) => <li key={n.href}><Link href={n.href} className="inline-flex min-h-9 items-center hover:underline">{n.label}</Link></li>)}
        </ul>
        <p className="mt-6 max-w-3xl text-[14px] leading-relaxed text-mist">
          Weather and forecasts are real (NASA POWER, Open-Meteo archives). The village, its bookings and the drive are simulated. Prices and
          factors come from publications, or are our own assumptions and marked so. Built for the Schneider Electric Yuva Yodha
          Energy Tech Hackathon 2026, Challenge 1.
        </p>
      </div></footer>
    </div>
  );
}

const inWords = (n: number) => ["no", "one", "two", "three", "four", "five", "six", "seven"][n] ?? String(n);

function Clock({ t, label, dark = false }: { t: string; label: string; dark?: boolean }) {
  return (
    <div className={`flex items-center gap-3 ${dark ? "text-ink" : "text-sun-ink"}`}>
      <span className="num whitespace-nowrap text-[15px] font-medium">{t}</span>
      <span className={`h-px w-10 max-sm:w-6 ${dark ? "bg-ink/40" : "bg-sun/50"}`} />
      <span className={`text-[14px] ${dark ? "text-ink/80" : "text-mist"}`}>{label}</span>
    </div>
  );
}

const SKY: [number, number[], number[]][] = [
  // [minute of the day, horizon RGBA, paper RGB]: dawn, morning, before noon, the cloud, dusk, evening. Always light, always readable.
  [330, [246, 196, 120, 0.5], [251, 245, 231, 1]],
  [480, [246, 210, 130, 0.4], [252, 247, 235, 1]],
  [600, [250, 224, 150, 0.35], [253, 249, 238, 1]],
  [690, [150, 180, 188, 0.4], [243, 241, 231, 1]],
  [1080, [226, 140, 100, 0.34], [251, 241, 226, 1]],
  [1140, [185, 207, 143, 0.4], [248, 244, 230, 1]],
];

/** The story's clock: chapter times between chapters; inside the pinned day, the time of its step. It only goes forward:
 *  until the day begins it is 6 am at the latest, and after the day it is 6 pm at the earliest. */
function storyMinutes(): number {
  const day = document.querySelector<HTMLElement>(".day");
  let from = 330, to = 1140;
  if (day) {
    const r = day.getBoundingClientRect();
    if (r.top > 1) to = 360;
    else if (r.bottom >= window.innerHeight - 1) return Number(day.dataset.min || 360);
    else from = 1080;
  }
  const mark = window.innerHeight * 0.45;
  const anchors: [string, number][] = [[".hero", 330], [".problem", 330], [".beam-wrap", 360], [".day", 360], [".dusk", 1080], ["#proof", 1110], ["#schneider", 1140]];
  const pts = anchors
    .map(([sel, m]) => [document.querySelector<HTMLElement>(sel)?.getBoundingClientRect().top ?? Infinity, m] as [number, number])
    .filter(([y]) => Number.isFinite(y));
  let m = pts[0]?.[1] ?? 360;
  for (let i = 0; i < pts.length; i++) {
    const [y0, m0] = pts[i];
    const next = pts[i + 1];
    if (y0 <= mark) m = m0;
    if (y0 <= mark && next && next[0] > mark && next[1] > m0) m = m0 + ((mark - y0) / (next[0] - y0)) * (next[1] - m0);
  }
  return Math.max(from, Math.min(to, m));
}

let skyMinute = 330;

/** Paint the sky, the sun on its arc and the corner clock for a scroll progress p (0..1). */
function paintSky(p: number, sky: HTMLDivElement | null, sun: SVGCircleElement | null, hud: HTMLDivElement | null) {
  const mins = storyMinutes();
  skyMinute += (mins - skyMinute) * 0.06; // the light follows the clock slowly, also when the day jumps to its next step
  const i = Math.max(0, SKY.findIndex(([q]) => q >= skyMinute) - 1);
  const [q0, h0, z0] = SKY[i];
  const [q1, h1, z1] = SKY[Math.min(SKY.length - 1, i + 1)];
  const k = q1 > q0 ? (skyMinute - q0) / (q1 - q0) : 0;
  const mix = (a: number[], b: number[]) => a.map((v, j) => (j < 3 ? Math.round(v + (b[j] - v) * k) : +(v + (b[j] - v) * k).toFixed(3)));
  const h = mix(h0, h1);
  const z = mix(z0, z1);
  const sx = 0.9 - 0.8 * p;
  if (sky) sky.style.background = `radial-gradient(120% 70% at ${sx * 100}% 100%, rgba(${h.join(",")}) 0%, transparent 70%), rgb(${z.slice(0, 3).join(",")})`;
  if (sun) {
    // the same quadratic arc as the HUD path: M4 24 Q32 -8 60 24
    const u = Math.min(1, Math.max(0, (skyMinute - 360) / 720));
    sun.setAttribute("cx", String((1 - u) * (1 - u) * 4 + 2 * (1 - u) * u * 32 + u * u * 60));
    sun.setAttribute("cy", String((1 - u) * (1 - u) * 24 + 2 * (1 - u) * u * -8 + u * u * 24));
    sun.style.opacity = mins === 690 ? "0.45" : "1";
  }
  if (hud) {
    const clock = hud.querySelector('[data-hud="clock"]'), h = Math.floor(mins / 60);
    if (clock) clock.textContent = `${((h + 11) % 12) + 1}:${String(Math.floor(mins % 60)).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`;
  }
}
