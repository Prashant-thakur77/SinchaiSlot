"use client";

import { useSyncExternalStore } from "react";

/** The guided path: each stop is one page, one thing to press and one thing to watch. */
type Stop = { at: string; href: string; where: string; press: string; phone?: string; look: string; cloud?: boolean };
export const TOUR: Stop[] = [
  { at: "0:00", href: "/phone", where: "Farmer phone", press: "Press Missed call, then 1, then Pay.", look: "Saathi calls back in Maithili with a time and one price for the field. Then ring as the farmer who hears no: that is the new part." },
  { at: "0:25", href: "/twin", where: "Today in the village", cloud: true, press: "Press Go to the cloud at the top.", phone: "Press Menu, then Go to the cloud.", look: "A cloud covers the sun, the plan moves, and Ramesh's phone rings with his new time." },
  { at: "0:50", href: "/drive#changeover", where: "Altivar drive", press: "Press Switch to flour mill.", look: "Stop, standstill, contactor open, new settings, contactor closed, start. Never two machines at once." },
  { at: "1:10", href: "/lab", where: "Proof", press: "Read the two tables.", look: "Three ways to run one pump, then the same three with the same mill and cutter for everybody." },
];

const KEY = "tour";
const watchers = new Set<() => void>();
const read = () => { try { return sessionStorage.getItem(KEY); } catch { return null; } };
export function setTour(i: number | null) {
  try {
    if (i === null) sessionStorage.removeItem(KEY);
    else sessionStorage.setItem(KEY, String(i));
  } catch {}
  watchers.forEach((w) => w());
}
/** The stop the visitor is at, or null when nobody asked for the tour. */
export function useTour(): number | null {
  const v = useSyncExternalStore((w) => { watchers.add(w); return () => void watchers.delete(w); }, read, () => null);
  const i = v === null ? NaN : Number(v);
  return Number.isInteger(i) && i >= 0 && i < TOUR.length ? i : null;
}
