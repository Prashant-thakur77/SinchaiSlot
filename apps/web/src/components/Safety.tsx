"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, useNet } from "@/lib/api";

/** Tells the visitor when a button did not work or the server is away, instead of leaving them guessing. */
export function Safety() {
  const net = useNet();
  const operator = usePathname() === "/mitra"; // the operator app says it in its own language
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

  const note = operator ? null : net === "saved" ? "The live village is not answering. You are looking at a saved copy of its day at 9:45 in the morning; it switches back by itself."
    : net === "down" ? "The live village is not answering. Trying again…" : null;
  if (!note && !toast) return null;
  return (
    <div className="safety pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4" aria-live="polite">
      {toast && <p role="alert" className="pointer-events-auto max-w-lg rounded-2xl bg-ink px-5 py-3 text-[15px] text-paper shadow-lg">{toast}</p>}
      {note && <p className="pointer-events-auto max-w-lg rounded-2xl border border-sun-deep bg-night px-5 py-3 text-[15px] text-ink shadow-lg">{note}</p>}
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
