"use client";

import { useSyncExternalStore } from "react";

/** The guided path: each stop is one thing to press and one thing to watch. `aim` finds what has to be pressed. */
type Stop = { at: string; href: string; where: string; press: string; pressOnPhone?: string; look: string; lookOnPhone?: string; aim: string; farmer?: "yes" | "no"; cloud?: boolean };
export const TOUR: Stop[] = [
  { at: "0:00", href: "/phone", where: "A clear no", farmer: "no", aim: "[data-aim=no]", press: "Press “Ring as Mamta, who hears no”.", look: "The sun cannot finish this field, so Saathi says no at once and offers to ask another pump." },
  { at: "0:25", href: "/phone", where: "A yes", farmer: "yes", aim: "[data-aim=call]", press: "Press Missed call, then 1, then Pay.", look: "Ramesh hears a time and one price for his field. Nothing is booked before the 1." },
  { at: "0:45", href: "/twin", where: "The cloud", cloud: true, aim: "[data-aim=cloud]", press: "Press Go to the cloud.", look: "The plan moves, and Ramesh's phone rings with his new time." },
  { at: "1:05", href: "/twin#your-phone", where: "Your own phone", aim: "[data-aim=code]", press: "Press Show the code and scan it with your phone.", pressOnPhone: "Press Use this phone.", look: "Book and pay on it, then send the cloud: now your phone rings.", lookOnPhone: "Book and pay as a farmer, then send the cloud: now this phone rings." },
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
