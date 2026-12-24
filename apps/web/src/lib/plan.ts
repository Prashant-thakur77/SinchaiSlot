/** The plan of one day as blocks on a line from 6 am to 6 pm. */
export type Half = { start: string; action: string; farmer: string | null };
export type Block = { key: string; from: number; to: number };

const DAY0 = 6 * 60, SPAN = 12 * 60;
export const min = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
export const hhmm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
/** Where a minute stands on the day's line, in per cent. */
export const pct = (m: number) => ((m - DAY0) / SPAN) * 100;

/** Half hours joined to blocks. A machine that runs twice in a day gets two blocks. */
export function blocks(slots: Half[]): Block[] {
  const out: (Block & { who: string })[] = [];
  const seen: Record<string, number> = {};
  for (const s of slots) {
    if (s.action === "idle") continue;
    const who = s.farmer ?? s.action, t = min(s.start), last = out[out.length - 1];
    if (last && last.who === who && last.to === t) last.to = t + 30;
    else out.push({ who, key: `${who}-${(seen[who] = (seen[who] ?? -1) + 1)}`, from: t, to: t + 30 });
  }
  return out;
}
export const whose = (key: string) => key.slice(0, key.lastIndexOf("-"));
export const short = (name?: string | null) => name?.split(" ")[0] ?? "";
export const MACHINE: Record<string, { cls: string; name: string; wheel?: boolean }> = {
  mill: { cls: "bg-sun", name: "Mill", wheel: true },
  chaff: { cls: "bg-chaff", name: "Cutter", wheel: true },
  battery: { cls: "bg-leaf", name: "Batteries" },
};
