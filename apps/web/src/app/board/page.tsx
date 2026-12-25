"use client";

import Link from "next/link";
import { useState } from "react";
import { BoardSheet, type Lang } from "@/components/Board";
import { Mark } from "@/components/Shell";

const LONGEST = 40; // letters that fit on one line of the sheet

/** The board that hangs at the pump. The operator fills in the numbers and prints it on one A4 or A3 sheet. */
export default function BoardPage() {
  const [lang, setLang] = useState<Lang>("hi");
  const [who, setWho] = useState({ number: "", keeper: "", complain: "" });
  const [perHa, setPerHa] = useState("");
  const here = Number(perHa);
  const field = (k: keyof typeof who, label: string) => (
    <label className="flex min-w-0 flex-1 flex-col text-[15px] text-fog">
      {label}
      <input value={who[k]} maxLength={LONGEST} onChange={(e) => setWho({ ...who, [k]: e.target.value })} className="mt-1 min-h-11 w-full min-w-0 rounded-xl border border-soil bg-paper px-3 text-[16px] text-ink" />
      {who[k].length >= LONGEST && <span role="status" className="mt-1 text-[14px]">The line on the sheet is full: {LONGEST} letters fit.</span>}
    </label>
  );
  return (
    <div className="min-h-dvh bg-night-3 pb-10 print:bg-white print:pb-0">
      <div className="mx-auto max-w-[820px] px-4 py-5 print:hidden">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link href="/" aria-label="SinchaiSlot, home" className="flex min-h-11 items-center gap-2"><Mark /><span className="font-display text-[22px]">SinchaiSlot</span></Link>
          <span className="flex flex-wrap gap-2">
            <button onClick={() => setLang(lang === "hi" ? "en" : "hi")} className="min-h-11 rounded-full border border-ink/25 px-4 text-[15px]">{lang === "hi" ? "Read it in English" : "हिन्दी में देखें"}</button>
            <button onClick={() => window.print()} className="min-h-11 rounded-full bg-ink px-5 text-[15px] font-semibold text-paper">Print</button>
          </span>
        </div>
        <p className="mt-3 text-[16px] text-fog">One sheet for the wall of the pump house. Fill in the lines and print it. <Link href="/mitra" className="whitespace-nowrap underline underline-offset-4">To the operator app</Link></p>
        <div className="mt-4 grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {field("number", "Number for missed calls")}
          {field("keeper", "Name of the operator")}
          {field("complain", "Number for complaints")}
          <label className="flex min-w-0 flex-1 flex-col text-[15px] text-fog">
            Kattha in a hectare here
            <input value={perHa} type="number" inputMode="numeric" min={20} max={120} placeholder="55" onChange={(e) => setPerHa(e.target.value)} className="num mt-1 min-h-11 w-full min-w-0 rounded-xl border border-soil bg-paper px-3 text-[16px] text-ink" />
          </label>
        </div>
      </div>

      <main className="board mx-auto max-w-[820px] shadow-lg print:max-w-none print:shadow-none"><BoardSheet lang={lang} who={{ ...who, perHa: here >= 20 && here <= 120 ? here : undefined }} /></main>
      <style>{`@media print { @page { size: A4 portrait; margin: 0 } html, body { background: #fff } .board { zoom: 0.87; min-height: 100vh; -webkit-print-color-adjust: exact; print-color-adjust: exact } }`}</style>
    </div>
  );
}
