"use client";

import { useEffect, useRef, useState } from "react";
import { Qr } from "@/components/Qr";
import { useApi } from "@/lib/api";
import { joinLink } from "@/lib/village";

/** Top-bar button: opens a QR code that puts a phone into this visitor's village as one of its farmers. */
export function JoinByPhone() {
  const [open, setOpen] = useState(false);
  const [link, setLink] = useState("");
  const [copied, setCopied] = useState(false);
  const { data } = useApi<{ phones: number }>(open ? "/api/village/mine" : null, 2000);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("pointerdown", away);
    window.addEventListener("keydown", esc);
    return () => {
      window.removeEventListener("pointerdown", away);
      window.removeEventListener("keydown", esc);
    };
  }, [open]);

  return (
    <div ref={box} className="relative">
      <button
        aria-expanded={open}
        onClick={() => {
          setLink(joinLink());
          setCopied(false);
          setOpen((o) => !o);
        }}
        className="rounded-full bg-ink px-3 py-1 text-[13px] font-medium text-paper hover:bg-fog"
      >
        Join by phone
      </button>
      {open && (
        <div role="dialog" aria-label="Join by phone" className="absolute right-0 top-[calc(100%+10px)] z-30 w-[276px] rounded-[18px] border border-soil bg-paper p-4 shadow-[0_18px_50px_-14px_rgba(90,66,20,.45)]">
          <div className="flex justify-center"><Qr text={link} size={208} label="QR code: join this village by phone" /></div>
          <p className="mt-3 text-[15px] font-semibold leading-snug">Scan it. Your phone becomes a farmer in this village.</p>
          <p className="mt-1 text-[13px] leading-snug text-mist">Book water, pay, and watch the plan on this screen change. Nothing you do here moves anyone else&apos;s demo.</p>
          <div className="mt-3 flex items-center justify-between gap-2">
            <button
              onClick={() => navigator.clipboard.writeText(link).then(() => setCopied(true)).catch(() => {})}
              className="min-h-9 rounded-full border border-soil px-3 text-[13px] text-fog hover:bg-night-3"
            >
              {copied ? "Copied" : "Copy the link"}
            </button>
            <a href={link} target="_blank" rel="noreferrer" className="text-[13px] text-fog underline underline-offset-4">Open it here</a>
            <span className="num text-[13px] text-mist" aria-live="polite">{data?.phones ?? 0} joined</span>
          </div>
        </div>
      )}
    </div>
  );
}
