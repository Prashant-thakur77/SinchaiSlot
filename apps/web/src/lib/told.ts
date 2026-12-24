import { spoken } from "@/lib/day";

type Time = { at: string; kind: string; start: string | null; end: string | null };
export type Timed = { slot_start: string | null; slot_end: string | null; status: string; times?: Time[] };

/** One booking, one line: when it was booked for, whether it was called forward, and until when it runs now. */
export function toldLine(b: Timed): string {
  const [first, ...later] = b.times ?? [];
  if (!first?.start || !first.end) return b.slot_start && b.slot_end ? `${spoken(b.slot_start)} to ${spoken(b.slot_end)}` : "no time today";
  const done = b.status === "completed";
  if (!later.length) return done ? `Booked ${spoken(first.start)}, field watered` : `Booked ${spoken(first.start)} to ${spoken(first.end)}`;
  const parts = [`Booked ${spoken(first.start)}`];
  let start = first.start;
  for (const t of later) {
    if (!t.start || t.start === start) continue;
    if (t.start < start) parts.push(`called forward to ${spoken(t.start)}`);
    else if (t.at < start) parts.push(`moved to ${spoken(t.start)}`); // a field that has water already keeps the start it had
    else continue;
    start = t.start;
  }
  const end = later.at(-1)!.end;
  parts.push(done ? "field watered" : end ? `now until ${spoken(end)}` : "no water today");
  return parts.join(", ");
}
