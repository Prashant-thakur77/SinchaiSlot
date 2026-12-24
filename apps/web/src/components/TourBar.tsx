"use client";

import Link from "next/link";
import { useEffect } from "react";
import { farmerForTheCloud } from "@/lib/ramesh";
import { setTour, TOUR, useTour } from "@/lib/tour";

/** At the foot of every page while the tour is on: what to press here, what to watch, and the way on. */
export function TourBar({ path }: { path: string }) {
  const i = useTour();
  // The stop with the cloud needs a farmer to call, also when the visitor left the phone before booking or paying.
  const cloudNext = i !== null && TOUR[i].cloud && TOUR[i].href === path;
  useEffect(() => { if (cloudNext) farmerForTheCloud().catch(() => {}); }, [cloudNext]);
  if (i === null) return null;
  const s = TOUR[i], next = TOUR[i + 1], here = s.href.split("#")[0] === path;
  return (
    <aside aria-label="Guided tour" data-tour className="sticky bottom-0 z-20 border-t-2 border-ink bg-[#f7dca2] px-4 py-3 text-ink md:px-8">
      <div className="mx-auto flex max-w-[1320px] flex-wrap items-center gap-x-6 gap-y-2">
        <p className="min-w-0 flex-1 basis-[18rem] text-[15px] leading-snug">
          <span className="num mr-2 text-[14px]">{i + 1} of {TOUR.length}</span>
          {here ? <><b className={`font-semibold ${s.phone ? "max-md:hidden" : ""}`}>{s.press}</b>{s.phone && <b className="font-semibold md:hidden">{s.phone}</b>} <span className="hidden sm:inline">{s.look}</span></> : <b className="font-semibold">You left the tour at “{s.where}”.</b>}
        </p>
        <div className="flex items-center gap-2">
          <button onClick={() => setTour(null)} className="min-h-11 rounded-full px-3 text-[15px] underline underline-offset-4">End</button>
          {!here ? (
            <Link href={s.href} className="inline-flex min-h-11 items-center rounded-full bg-ink px-5 text-[15px] font-medium text-paper">Back to it</Link>
          ) : next ? (
            <Link href={next.href} onClick={() => setTour(i + 1)} className="inline-flex min-h-11 items-center rounded-full bg-ink px-5 text-[15px] font-medium text-paper">Next: {next.where}</Link>
          ) : (
            <Link href="/judge#questions" onClick={() => setTour(null)} className="inline-flex min-h-11 items-center rounded-full bg-ink px-5 text-[15px] font-medium text-paper">Done. Five questions</Link>
          )}
        </div>
      </div>
    </aside>
  );
}
