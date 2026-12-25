"use client";

import { useSyncExternalStore } from "react";
import { getJSON, postJSON } from "@/lib/api";
import { AGAIN, CLOUD } from "@/lib/day";
import { farmerForTheCloud, sayForRamesh } from "@/lib/ramesh";
import type { Snapshot } from "@/lib/types";

/** What is being done to the day right now, in a sentence, and how far the clock got the last time. */
type Play = { line: string | null; reached: string | null };
const REST: Play = { line: null, reached: null };
let now = REST;
let forget: ReturnType<typeof setTimeout> | undefined;
const watchers = new Set<() => void>();
const set = (p: Play) => { now = p; watchers.forEach((w) => w()); };

/** The sentence to show in place of the clock's own while the day is played, also for the moment until the page has the new time. */
export function usePlaying(clock?: string): string | null {
  const p = useSyncExternalStore((w) => { watchers.add(w); return () => void watchers.delete(w); }, () => now, () => REST);
  return p.line ?? (p.reached && clock && clock < p.reached ? "Playing the day…" : null);
}

/** Runs one change of the day. Every page says at once that it is under way. `fn` returns the day as it stands afterwards. */
export async function playDay(line: string, fn: () => Promise<{ clock?: string } | void>): Promise<void> {
  clearTimeout(forget);
  set({ line, reached: null });
  let reached: string | null = null;
  try {
    reached = (await fn())?.clock ?? null;
  } finally {
    set({ line: null, reached });
    forget = setTimeout(() => set(REST), 3000);
  }
}

export const runTo = (hhmm: string) => postJSON<Snapshot>("/api/demo/run_to", { hhmm });
export const newDay = () => postJSON<Snapshot>("/api/demo/reset");
const nextMorning = () => postJSON<Snapshot>("/api/demo/next-morning");

/** Only the first day has the cloud of the story. */
export const firstDay = (s: Snapshot | null) => (s?.day_no ?? 1) === 1;
export const SUNDOWN = "18:00";

/** Sundown first, when whoever still waits for paid water is called, and with the next press the morning after. */
export const onward = (s: Snapshot): Promise<void> => {
  sayForRamesh(null);
  return s.clock < SUNDOWN ? playDay("The day runs until the sun is down…", () => runTo("18:30")) : playDay("The night passes…", nextMorning);
};

let known: Pick<Snapshot, "server_since" | "day" | "clock"> | null = null;
let restarted = false;
const KNOWN = "server-since";
const heard = new Set<() => void>();
const setRestarted = (v: boolean) => { restarted = v; heard.forEach((w) => w()); };

/** Notices that the server was started again and this visitor's day was lost with it. Survives a change of page. */
export function watchServer(s: Snapshot): void {
  if (!s.server_since) return;
  try {
    known ??= JSON.parse(sessionStorage.getItem(KNOWN) ?? "null");
  } catch {}
  if (known && known.server_since !== s.server_since && s.day + s.clock < known.day + known.clock) setRestarted(true);
  known = { server_since: s.server_since, day: s.day, clock: s.clock };
  try {
    sessionStorage.setItem(KNOWN, JSON.stringify(known));
  } catch {}
}
export const useRestarted = (): [boolean, () => void] => [
  useSyncExternalStore((w) => { heard.add(w); return () => void heard.delete(w); }, () => restarted, () => false),
  () => setRestarted(false),
];

/** The cloud always has a farmer to call: a day that is past it starts again, and Ramesh books and pays if nobody has.
 *  Where it has come already the scene plays once more. */
export async function bringCloud(day: Snapshot | null): Promise<void> {
  sayForRamesh(null);
  if (day?.cloud_applied && firstDay(day) && day.clock < CLOUD.over) return void window.dispatchEvent(new Event(AGAIN));
  await playDay("Playing the day until the cloud comes…", async () => {
    const stands = await getJSON<Snapshot>("/api/state");
    if (!firstDay(stands) || stands.clock >= CLOUD.at) await newDay();
    await farmerForTheCloud();
    return runTo(CLOUD.until);
  });
}
