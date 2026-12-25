"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { ApiError, useNet } from "@/lib/api";

let shut = false;
const watchers = new Set<() => void>();
const setShut = (v: boolean) => { shut = v; watchers.forEach((w) => w()); };

/** The line under the header while the server is away. It pushes the page down instead of lying on it, and can be closed until the next time. */
export function AwayNote({ className = "" }: { className?: string }) {
  const net = useNet();
  const closed = useSyncExternalStore((w) => { watchers.add(w); return () => void watchers.delete(w); }, () => shut, () => false);
  useEffect(() => { if (net === "ok" && shut) setShut(false); }, [net]);
  if (net === "ok" || closed) return null;
  return (
    <div role="status" data-testid="away" className={`relative flex items-center gap-3 bg-[#f7dca2] px-4 py-1 text-[15px] leading-snug text-ink md:px-8 ${className}`}>
      <p className="min-w-0 flex-1">The live village is not answering. {net === "saved" ? "This is a saved copy of its day, at 9:45 am." : "Trying again…"}</p>
      <button type="button" onClick={() => setShut(true)} className="min-h-10 shrink-0 rounded-full px-3 underline underline-offset-4">Close</button>
    </div>
  );
}

/** Tells the visitor when a button did not work, instead of leaving them guessing. */
export function Safety() {
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    // Any action that failed and was not handled where it was started ends up here.
    const failed = (e: PromiseRejectionEvent) => {
      if (!(e.reason instanceof ApiError)) return;
      e.preventDefault();
      setToast(e.reason.message);
    };
    window.addEventListener("unhandledrejection", failed);
    return () => window.removeEventListener("unhandledrejection", failed);
  }, []);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 6000);
    return () => clearTimeout(t);
  }, [toast]);

  if (!toast) return null;
  return (
    <div className="safety pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4" aria-live="polite">
      <p role="alert" className="pointer-events-auto max-w-lg rounded-2xl bg-ink px-5 py-3 text-[15px] text-paper shadow-lg">{toast}</p>
    </div>
  );
}

/** Shown in place of a page that could not be drawn. */
export function Broken({ retry }: { retry: () => void }) {
  return (
    <main className="mx-auto flex min-h-[70vh] max-w-xl flex-col justify-center gap-5 px-6 py-16">
      <h1 className="h-page">This page could not be drawn</h1>
      <p className="text-[17px] leading-relaxed text-fog">Nothing was lost: bookings and receipts are kept on the server. Try again, or go on from another page.</p>
      <div className="flex flex-wrap gap-3">
        <button onClick={retry} className="rounded-full bg-ink px-6 py-3 text-[16px] font-medium text-paper hover:bg-fog">Try again</button>
        <Link href="/" className="rounded-full border border-ink/40 px-6 py-3 text-[16px] hover:bg-ink/5">Start page</Link>
        <Link href="/twin" className="rounded-full border border-ink/40 px-6 py-3 text-[16px] hover:bg-ink/5">Today in the village</Link>
      </div>
    </main>
  );
}
