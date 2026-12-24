"use client";

import { type ReactNode, useEffect, useRef } from "react";

/** A panel that shows its question and its result, and opens for the details. A link to its id opens it. */
export function Fold({ id, title, right, className = "", children }: { id?: string; title: ReactNode; right?: ReactNode; className?: string; children: ReactNode }) {
  const box = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (!id) return;
    const show = () => {
      if (location.hash !== `#${id}` || !box.current) return;
      box.current.open = true;
      box.current.scrollIntoView();
    };
    show();
    window.addEventListener("hashchange", show);
    return () => window.removeEventListener("hashchange", show);
  }, [id]);
  return (
    <details ref={box} id={id} className={`group min-w-0 scroll-mt-24 rounded-[20px] border border-soil bg-night-2 ${className}`}>
      <summary className="grid min-h-14 cursor-pointer list-none grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 rounded-[20px] px-5 py-3 hover:bg-night-3/50 [&::-webkit-details-marker]:hidden">
        <span className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5">
          <h2 className="text-[18px] font-semibold leading-snug">{title}</h2>
          {right && <span className="text-[15px] text-fog">{right}</span>}
        </span>
        <svg viewBox="0 0 20 20" className="h-5 w-5 shrink-0 text-mist group-open:rotate-180 motion-safe:transition-transform" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M5 8l5 5 5-5" /></svg>
      </summary>
      <div className="min-w-0 border-t border-soil p-5">{children}</div>
    </details>
  );
}
