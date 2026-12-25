"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useNet } from "@/lib/api";
import { farmerForTheCloud } from "@/lib/ramesh";
import { bringIntoView, useMedia } from "@/lib/screen";
import { setTour, TOUR, useTour } from "@/lib/tour";

const MOVES = ["wheel", "touchmove", "pointerdown", "keydown"] as const;
/** Brings what has to be pressed between the header and the bar, as soon as it is there and until the visitor moves. */
function show(aim: string): () => void {
  let left = 24;
  const stop = () => {
    clearInterval(look);
    for (const m of MOVES) window.removeEventListener(m, stop);
  };
  const look = setInterval(() => {
    const it = [...document.querySelectorAll<HTMLElement>(aim)].find((e) => e.offsetParent !== null);
    if (it) bringIntoView(it, it);
    if (--left <= 0) stop();
  }, 250);
  for (const m of MOVES) window.addEventListener(m, stop, { passive: true });
  return stop;
}

/** At the foot of every page while the tour is on: what to press here, what to watch, and the way on. */
export function TourBar({ path }: { path: string }) {
  const i = useTour();
  const away = useNet() !== "ok";
  const small = !useMedia("(min-width: 768px)");
  const stop = i === null ? null : TOUR[i];
  const here = !!stop && stop.href.split("#")[0] === path;
  // The stop with the cloud needs a farmer to call, also when the visitor left the phone before booking or paying.
  const cloudNext = here && !!stop.cloud;
  useEffect(() => { if (cloudNext) farmerForTheCloud().catch(() => {}); }, [cloudNext]);
  const aim = here ? stop.aim : null;
  useEffect(() => (aim ? show(aim) : undefined), [aim]);
  if (i === null || !stop) return null;
  const next = TOUR[i + 1];
  const go = "inline-flex min-h-11 items-center rounded-full bg-ink px-5 text-[15px] font-medium text-paper";
  return (
    <aside aria-label="Guided tour" data-tour className="sticky bottom-0 z-20 border-t-2 border-ink bg-[#f7dca2] px-4 py-2 text-ink md:px-8 md:py-3">
      <div className="mx-auto flex max-w-[1320px] flex-wrap items-center gap-x-6 gap-y-1.5">
        <p className="min-w-0 flex-1 basis-[18rem] text-[14px] leading-snug md:text-[15px]">
          <span className="num mr-2">{i + 1} of {TOUR.length}</span>
          {here && away ? <>The live village is not answering, so nothing can be pressed now. <Link href="/#story" className="underline underline-offset-4">The first page tells the same day</Link>.</>
            : here ? <><b className="font-semibold">{(small && stop.pressOnPhone) || stop.press}</b> {(small && stop.lookOnPhone) || stop.look}</> : <b className="font-semibold">You left the tour at “{stop.where}”.</b>}
        </p>
        <div className="flex items-center gap-2">
          <button onClick={() => setTour(null)} className="min-h-11 rounded-full px-3 text-[15px] underline underline-offset-4">End</button>
          {!here ? <Link href={stop.href} className={go}>Back to it</Link>
            : next ? <Link href={next.href} onClick={() => setTour(i + 1)} className={go}>Next: {next.where}</Link>
              : <Link href="/judge#more" onClick={() => setTour(null)} className={go}>Done. What next?</Link>}
        </div>
      </div>
    </aside>
  );
}
