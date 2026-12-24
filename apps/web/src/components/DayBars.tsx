"use client";

import { useEffect, useRef, useState } from "react";
import { Motif } from "@/components/Art";
import { type Block, MACHINE, pct, short, whose } from "@/lib/plan";

const WATER = ["bg-[#b7dbe3]", "bg-water"];

/** The plan as blocks that slide to their new time when the step changes. A name is written only where it fits whole. */
export function DayBars({ plans, step, farmers, className = "h-[74px]" }: { plans: Block[][]; step: number; farmers: string[]; className?: string }) {
  const track = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    if (!track.current) return;
    const o = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    o.observe(track.current);
    return () => o.disconnect();
  }, []);
  const keys = [...new Set(plans.flat().map((b) => b.key))];
  return (
    <div ref={track} className={`relative rounded-xl bg-ink/[.07] ${className}`}>
      {keys.map((k) => {
        const who = whose(k), look = MACHINE[who], name = look?.name ?? short(who);
        const here = plans[step]?.find((b) => b.key === k);
        const before = plans.slice(0, step).reverse().flat().find((b) => b.key === k);
        const at = here ?? before ?? plans.flat().find((b) => b.key === k)!;
        const px = ((at.to - at.from) / 720) * width, fits = px >= name.length * 9 + 18;
        return (
          <div key={k} aria-hidden
            className={`absolute inset-y-0 flex items-center gap-2 overflow-hidden whitespace-nowrap rounded-xl border-[3px] border-night text-[15px] font-semibold text-ink transition-[left,width,opacity,translate] duration-900 ease-[cubic-bezier(.3,.9,.2,1)] md:text-[17px] ${fits ? "pl-2.5" : ""} ${look?.cls ?? WATER[farmers.indexOf(who) % 2] ?? WATER[1]}`}
            style={{ left: `${pct(at.from)}%`, width: `${pct(at.to) - pct(at.from)}%`, opacity: here ? 1 : 0, translate: here ? "0 0" : before ? "0 70%" : "0 -70%", zIndex: look ? 1 : 2 }}>
            {look?.wheel && px >= name.length * 9 + 76 && <span className="art-turn"><Motif name="wheel" size={46} /></span>}
            {fits && name}
          </div>
        );
      })}
    </div>
  );
}

/** The hours under the blocks. */
export function DayHours() {
  return (
    <div className="num relative mt-1.5 h-5 text-[14px] text-mist" aria-hidden>
      {[8, 10, 12, 14, 16].map((h) => <span key={h} className="absolute -translate-x-1/2" style={{ left: `${pct(h * 60)}%` }}>{((h + 11) % 12) + 1} {h < 12 ? "am" : "pm"}</span>)}
    </div>
  );
}
