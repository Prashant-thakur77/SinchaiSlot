"use client";

import { type ReactNode, useEffect, useRef } from "react";

/** A question that must be answered before anything happens. Esc, a click outside and the first button all mean no. */
export function Ask({ title, onClose, children, lang }: { title: ReactNode; onClose: () => void; children: ReactNode; lang?: string }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = box.current;
    if (d && !d.open) d.showModal();
  }, []);
  return (
    <dialog ref={box} lang={lang} aria-labelledby="ask-title" onClose={onClose} onClick={(e) => e.target === e.currentTarget && onClose()}
      className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-[20px] border border-soil bg-paper p-0 text-ink backdrop:bg-ink/50">
      <div className="p-5">
        <h2 id="ask-title" className="text-[19px] font-semibold leading-snug">{title}</h2>
        {children}
      </div>
    </dialog>
  );
}
