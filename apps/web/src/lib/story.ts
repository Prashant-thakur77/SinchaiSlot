import { spoken } from "@/lib/day";
import { type Half, hhmm, min } from "@/lib/plan";
import type { Snapshot } from "@/lib/types";

type Call = Snapshot["callbacks"][number];
/** One plan that was made during the day, as the server wrote it down. */
export type Made = { ts: string; version: number; reason: string; changes: { subject: string; household: string | null; old_slots: string[]; new_slots: string[] }[] };
export type Told = { name: string; parts: string[]; until: string | null; calls: Call[] };
export type Cloud = { at: string; plans: { at: string; slots: Half[] }[]; told: Told | null };

const RETIMED = ["moved", "dropped", "added", "less"];
const time = (ts: string) => ts.slice(11, 16);

/** The slots before a change: what it gave is taken back, what it took is given back. */
function undo(slots: Half[], made: Made, names: Map<string, string>): Half[] {
  const next = slots.map((s) => ({ ...s }));
  const set = (start: string, v: Omit<Half, "start">) => { const s = next.find((x) => x.start === start); if (s) Object.assign(s, v); };
  for (const c of made.changes) for (const t of c.new_slots) if (!c.old_slots.includes(t)) set(t, { action: "idle", farmer: null });
  for (const c of made.changes) for (const t of c.old_slots) set(t, names.has(c.subject) ? { action: "req", farmer: names.get(c.subject)! } : c.household ? { action: "req", farmer: "" } : { action: c.subject, farmer: null });
  return next;
}

/** The day around the cloud: the plans one after the other, and what one farmer was told, all from what the server kept. */
export function cloudOf(snap: Snapshot, made: Made[] | null): Cloud | null {
  if (!snap.cloud_applied || !snap.slots?.length) return null;
  const at = snap.cloud_at ?? "11:30";
  const calls = (snap.callbacks ?? []).filter((c) => RETIMED.includes(c.change.kind));
  const now = calls.filter((c) => c.at === at || (c.at > at && c.at <= hhmm(min(at) + 10)));
  const hero = now.find((c) => c.farmer_id === "H01") ?? now[0];
  const his = hero ? calls.filter((c) => c.farmer_id === hero.farmer_id).sort((a, b) => a.at.localeCompare(b.at)) : [];

  const names = new Map<string, string>();
  for (const s of snap.slots) if (s.booking_id && s.farmer) names.set(s.booking_id, s.farmer);
  for (const c of snap.callbacks ?? []) names.set(c.change.subject, c.name);
  const list = [...(made ?? [])].filter((m) => m.version > 1).sort((a, b) => a.version - b.version);
  // Walk back from the plan that stands now to the one before the first call.
  const cloud = list.findLastIndex((m) => time(m.ts) === at && m.reason.startsWith("cloud"));
  const plans: Cloud["plans"] = [];
  if (cloud >= 0) {
    let slots: Half[] = snap.slots;
    const after: Half[][] = [];
    for (let i = list.length - 1; i >= 0; i--) { after[i] = slots; slots = undo(slots, list[i], names); }
    const first = his[0] && his[0] !== hero ? list.findIndex((m) => time(m.ts) === his[0].at && m.changes.some((c) => c.subject === his[0].change.subject)) : -1;
    const from = first >= 0 && first < cloud ? first : cloud;
    plans.push({ at: "06:00", slots: from > 0 ? after[from - 1] : slots });
    if (from < cloud) plans.push({ at: time(list[from].ts), slots: after[cloud - 1] });
    plans.push({ at, slots: after[cloud] });
    if (his.length && his[his.length - 1].at > hero!.at) plans.push({ at: his[his.length - 1].at, slots: after[list.length - 1] });
  } else plans.push({ at, slots: snap.slots });

  let told: Told | null = null;
  if (hero) {
    const start = (c: Call) => { const t = c.change.new_slots[0]; return t && t < c.at ? c.at : t; };
    const end = (c: Call) => { const t = c.change.new_slots.at(-1); return t ? hhmm(min(t) + 30) : null; };
    const parts = his[0].change.old_slots[0] ? [`booked for ${spoken(his[0].change.old_slots[0])}`] : ["booked"];
    for (const c of his) {
      const s = start(c), e = end(c), old = c.change.old_slots[0];
      if (c === hero) parts.push(!e ? "a cloud has come: no water today" : !old ? `a cloud has come: now ${spoken(s!)} to ${spoken(e)}` : `a cloud has come: now until ${spoken(e)}`);
      else if (!e) parts.push("no water today");
      else if (c.at < hero.at) parts.push(old && s! < old ? `called forward to ${spoken(s!)}` : `moved to ${spoken(s!)}`);
      else parts.push(`then until ${spoken(e)}`);
    }
    // Later news replaces itself: only the last of it is still true.
    const k = his.indexOf(hero) + 1;
    told = { name: hero.name, parts: parts.length > k + 2 ? [...parts.slice(0, k + 1), parts.at(-1)!] : parts, until: end(his.at(-1)!), calls: his };
  }
  return { at, plans, told };
}
