"use client";

import Link from "next/link";
import { ArtDefs, Fish, Lotus, PumpHead, Wheat } from "@/components/Art";
import { BoardSheet } from "@/components/Board";

const ROOF = "M20 132 L96 22 Q350 4 604 22 L680 132 Q350 116 20 132Z";

/** The last picture of the story: the pump house, and on its wall the board that everybody can read. */
export function PumpHouse() {
  return (
    <section id="board" className="relative z-10 overflow-hidden bg-[linear-gradient(transparent,#f6d9a4_70%)] pt-[10vh]" aria-labelledby="t-board">
      <div className="mx-auto grid max-w-[1320px] gap-x-12 gap-y-10 px-5 md:px-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,690px)]">
        <div className="lg:pt-24">
          <h2 id="t-board" className="h-chapter">The price hangs on the wall, for everybody to read.</h2>
          <p className="mt-6 max-w-[44ch] text-[18px] leading-relaxed text-fog">
            One sheet at the pump, in big Hindi letters: what water costs for a kattha, how to ask for it, and which button stops the machine. No phone needed to know the price.
          </p>
          <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-3">
            <Link href="/twin?live=1" className="rounded-full bg-ink px-7 py-3.5 text-[17px] font-medium text-paper hover:bg-fog">See today in the village</Link>
            <Link href="/board" className="py-3 text-[16px] underline underline-offset-4 hover:text-fog">Read the board and print it</Link>
          </div>
        </div>
        <div className="relative z-10">
          <svg viewBox="0 0 700 140" className="relative z-10 -mb-3 block w-full" aria-hidden>
            <ArtDefs />
            <path d={ROOF} fill="var(--terra)" stroke="var(--ink)" strokeWidth="6" strokeLinejoin="round" />
            <path d={ROOF} fill="url(#h-scale)" stroke="var(--night)" strokeWidth="2.2" strokeLinejoin="round" />
            <path d="M96 22 Q350 4 604 22" fill="none" stroke="var(--ink)" strokeWidth="11" strokeLinecap="round" />
            <path d="M100 22 Q350 5 600 22" fill="none" stroke="var(--sun)" strokeWidth="5" strokeLinecap="round" />
          </svg>
          <div className="mx-[3%] border-x-[5px] border-ink bg-[#f7e7c3] px-[3%] pb-16 pt-9 md:mx-[7%] md:px-[4%] shadow-[inset_0_0_0_3px_var(--night),inset_0_18px_0_-6px_rgba(43,42,27,.16)] md:pb-24">
            <div className="relative">
              <svg viewBox="0 0 400 34" className="absolute -top-[26px] left-0 h-[30px] w-full" aria-hidden><path d="M90 34 L200 6 L310 34" fill="none" stroke="var(--ink)" strokeWidth="3" /><circle cx="200" cy="6" r="5" fill="var(--ink)" /></svg>
              <BoardSheet lang="hi" short className="border-[4px] border-ink shadow-[6px_7px_0_rgba(43,42,27,.2)]" />
            </div>
          </div>
        </div>
      </div>
      <svg viewBox="0 0 1440 200" preserveAspectRatio="xMidYMax slice" className="pointer-events-none relative z-20 -mt-[70px] block h-[120px] w-full md:-mt-[96px] md:h-[200px]" aria-hidden>
        <ArtDefs />
        <path d="M-20 92 Q300 52 640 84 T1460 74 V220 H-20Z" fill="var(--field)" stroke="var(--ink)" strokeWidth="5" />
        <path d="M-20 92 Q300 52 640 84 T1460 74 V220 H-20Z" fill="url(#h-ink2)" stroke="var(--night)" strokeWidth="2" />
        <path d="M-20 150 Q320 116 700 142 T1460 132 V220 H-20Z" fill="var(--water)" stroke="var(--ink)" strokeWidth="5" />
        <path d="M-20 150 Q320 116 700 142 T1460 132 V220 H-20Z" fill="url(#h-wave)" stroke="var(--night)" strokeWidth="2" />
        <g transform="translate(560 78) scale(.95)"><PumpHead /></g>
        {[...Array(9)].map((_, i) => <g key={i} transform={`translate(${84 + i * 44} ${70 + ((i * 37) % 14)}) scale(.86)`}><g className="art-sway" style={{ animationDelay: `${-i * 0.41}s` }}><Wheat /></g></g>)}
        <g transform="translate(860 172) scale(.5)"><g className="art-swim"><Fish /></g></g>
        <g transform="translate(1180 170) scale(.48)" className="art-bob"><Lotus /></g>
        <g transform="translate(300 176) scale(.42)" className="art-bob"><Lotus fill="var(--sun)" /></g>
      </svg>
    </section>
  );
}
