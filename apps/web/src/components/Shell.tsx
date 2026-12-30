"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { Motif } from "@/components/Art";
import { DayBar } from "@/components/DayBar";
import { TourBar } from "@/components/TourBar";
import { useHoldTarget } from "@/lib/hold";

type Item = { href: string; label: string; hi?: string; main?: boolean; motif: string; what: string; icon: string };

export const NAV: Item[] = [
  { href: "/judge", main: true, label: "90-second tour", motif: "parrot", what: "Four stops, then the engineering, the numbers and five questions.", icon: "M4 12l5 5L20 6" },
  { href: "/twin", main: true, label: "Today in the village", motif: "sun", what: "See the fields, the pump and where the sun is going right now.", icon: "M3 12h4l3-8 4 16 3-8h4" },
  { href: "/planner", label: "Plan for the day", motif: "cloud", what: "Today's plan on the forecast. Drag a cloud across it to see what would move.", icon: "M4 6h16M4 12h10M4 18h6" },
  { href: "/cluster", label: "Three pumps", motif: "lotus", what: "Three pumps, one water table. Move a booking when one falls short.", icon: "M5 17a2 2 0 104 0 2 2 0 00-4 0M15 17a2 2 0 104 0 2 2 0 00-4 0M10 6a2 2 0 104 0 2 2 0 00-4 0M7 15l4-7M17 15l-4-7" },
  { href: "/phone", main: true, label: "Farmer phone", hi: "Saathi", motif: "parrot", what: "Give a missed call. Saathi calls back and books in the farmer's language.", icon: "M8 3h8v18H8zM11 18h2" },
  { href: "/mitra", label: "Operator app", motif: "pump", what: "The phone app of the operator, the person who runs the pump.", icon: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l3 2" },
  { href: "/board", label: "Board for the pump house", motif: "sun", what: "The price and the rules on one sheet for the pump-house wall.", icon: "M4 4h16v12H4zM8 8h8M8 12h5M12 16v4" },
  { href: "/hisaab", label: "Ask the accounts", motif: "pot", what: "Ask the accounts a question in plain words.", icon: "M4 19h16M7 15V9M12 15V5M17 15v-4" },
  { href: "/rollout", label: "Will it pay here?", motif: "pot", what: "Put in your own prices and see who earns what.", icon: "M12 21s7-6 7-11a7 7 0 10-14 0c0 5 7 11 7 11zM12 12.5a2.5 2.5 0 100-5 2.5 2.5 0 000 5z" },
  { href: "/ledger", label: "Receipts", motif: "fish", what: "Every litre has a receipt. Change one and see it caught.", icon: "M6 3h12v18l-3-2-3 2-3-2-3 2z" },
  { href: "/drive", main: true, label: "Altivar drive", motif: "wheel", what: "It runs the pump, the mill and the cutter. Cause a fault and watch what it does.", icon: "M4 5h16v14H4zM8 9h8M8 13h4" },
  { href: "/bench", label: "Real pump on the table", motif: "pump", what: "A small real pump that runs a booking and stops by itself.", icon: "M4 20h16M7 20v-7h6v7M13 15h3v-5a3 3 0 00-6 0M18 5v.5M16 7.5v.5M20 7.5v.5" },
  { href: "/lab", main: true, label: "Proof", motif: "tree", what: "How every number was tested, including what did not help.", icon: "M9 3v6L4 19h16L15 9V3" },
  { href: "/trace", label: "Step by step", motif: "vine", what: "Every step the assistants took, and what waited for a yes.", icon: "M5 5h4v4H5zM15 15h4v4h-4zM9 7h6v10" },
];
/** The page a path belongs to in the menu: the passport of one pump stands under the three pumps. */
const marked = (n: Item, path: string) => n.href === path || (n.href === "/cluster" && path.startsWith("/passport"));
const MAIN = NAV.filter((n) => n.main);
const MORE = NAV.filter((n) => !n.main);

function Icon({ d }: { d: string }) {
  return (
    <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={d} />
    </svg>
  );
}

function SideLink({ n, on }: { n: Item; on: boolean }) {
  return (
    <li>
      <Link href={n.href} aria-current={on ? "page" : undefined} className={`flex items-center gap-2.5 rounded-full px-3 py-2 text-[15px] transition-colors ${on ? "bg-sun/35 font-medium text-ink" : "text-fog hover:bg-night-3"}`}>
        <Icon d={n.icon} />
        <span className="flex-1 leading-tight">{n.label}{n.hi && <span className="block text-[14px] text-mist" lang="hi">{n.hi}</span>}</span>
      </Link>
    </li>
  );
}

export function Shell({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  const path = usePathname();
  const [palette, setPalette] = useState(false);
  const [more, setMore] = useState(false);
  const showMore = more || MORE.some((n) => marked(n, path));
  useHoldTarget(path);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const here = NAV.find((n) => n.href === path) ?? (path.startsWith("/passport") ? { motif: "lotus", what: "One pump on one page, for a lender or a funder." } : undefined);

  return (
    <div className="flex min-h-dvh">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-sun focus:px-3 focus:py-1 focus:text-ink">
        Skip to content
      </a>
      <nav aria-label="Main" className="sticky top-0 z-20 hidden h-dvh w-[208px] shrink-0 flex-col border-r border-soil bg-night md:flex">
        <Link href="/" className="flex items-center gap-2 px-4 py-4">
          <Mark />
          <span className="font-display text-[24px]">SinchaiSlot</span>
        </Link>
        <div className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 pt-2">
          <ul className="flex flex-col gap-0.5">{MAIN.map((n) => <SideLink key={n.href} n={n} on={marked(n, path)} />)}</ul>
          <div>
            <button onClick={() => setMore((v) => !v)} aria-expanded={showMore} aria-controls="more-screens" className="flex w-full items-center justify-between rounded-full px-3 py-1.5 text-[14px] text-mist hover:bg-night-3">
              More pages <span aria-hidden className={`transition-transform ${showMore ? "rotate-90" : ""}`}>›</span>
            </button>
            {showMore && <ul id="more-screens" className="mt-1 flex flex-col gap-0.5">{MORE.map((n) => <SideLink key={n.href} n={n} on={marked(n, path)} />)}</ul>}
          </div>
        </div>
        <button onClick={() => setPalette(true)} className="m-3 flex items-center justify-between rounded-full border border-soil px-3 py-1.5 text-[14px] text-mist hover:bg-night-3">
          Jump to… <kbd className="num">Ctrl K</kbd>
        </button>
      </nav>
      <div className="flex min-w-0 flex-1 flex-col">
        <DayBar title={<><Mark /><span className="font-display text-[21px]">SinchaiSlot</span></>} menu={(
          <ul className="flex flex-col gap-0.5">{NAV.map((n) => <SideLink key={n.href} n={n} on={marked(n, path)} />)}</ul>
        )} />
        <main id="main" className="mx-auto w-full min-w-0 max-w-[1320px] flex-1 overflow-x-hidden px-4 pb-16 pt-5 md:px-8 md:pt-7">
          <div className="mb-6 flex flex-wrap items-center gap-x-4 gap-y-3">
            <Motif name={here?.motif ?? "sun"} size={68} />
            <div className="min-w-0 flex-1 basis-60">
              <h1 className="h-page">{title}</h1>
              {here && <p className="mt-0.5 max-w-[62ch] text-[15px] text-mist">{here.what}</p>}
            </div>
            {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
          </div>
          {children}
        </main>
        <TourBar path={path} />
      </div>
      {palette && <Palette onClose={() => setPalette(false)} />}
    </div>
  );
}

/** Ctrl K: type a few letters, go to a page. A real dialog, so Tab stays inside and Esc closes it. */
function Palette({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const box = useRef<HTMLDialogElement>(null);
  const [q, setQ] = useState("");
  const items = NAV.filter((n) => `${n.label} ${n.hi ?? ""}`.toLowerCase().includes(q.toLowerCase()));
  const go = (href: string) => { router.push(href); onClose(); };
  useEffect(() => box.current?.showModal(), []);
  return (
    <dialog ref={box} aria-label="Go to a page" onClose={onClose} onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => {
        if (e.key !== "Tab") return; // past the last one, start again
        const all = [...e.currentTarget.querySelectorAll<HTMLElement>("input, button")], i = all.indexOf(document.activeElement as HTMLElement);
        if (e.shiftKey ? i <= 0 : i === all.length - 1) { e.preventDefault(); all[e.shiftKey ? all.length - 1 : 0].focus(); }
      }}
      className="mx-auto mt-[15vh] w-[calc(100%-2rem)] max-w-md rounded-lg border border-soil bg-night-2 p-0 text-ink backdrop:bg-ink/40">
      <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && items[0]) go(items[0].href); }}
        placeholder="Go to a page…" aria-label="Search pages" className="w-full border-b border-soil bg-transparent px-4 py-3 text-[16px] outline-none" />
      <ul className="max-h-80 overflow-y-auto p-1">
        {items.map((n) => (
          <li key={n.href}>
            <button onClick={() => go(n.href)} className="flex min-h-10 w-full items-center gap-2.5 rounded px-3 text-left text-[15px] text-fog hover:bg-night-3">
              <Icon d={n.icon} /> {n.label}
            </button>
          </li>
        ))}
        {items.length === 0 && <li className="px-3 py-2 text-[15px] text-mist">No page with this name.</li>}
      </ul>
    </dialog>
  );
}

export function Mark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <circle cx="16" cy="12" r="8" fill="var(--sun)" stroke="var(--ink)" strokeWidth="2" />
      <circle cx="13" cy="11" r="1.2" fill="var(--ink)" /><circle cx="19" cy="11" r="1.2" fill="var(--ink)" />
      <path d="M13 14.5q3 2.4 6 0" fill="none" stroke="var(--ink)" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M2 25q3.5-4 7 0t7 0 7 0 7 0" fill="none" stroke="var(--water-deep)" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}
