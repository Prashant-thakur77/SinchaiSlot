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
/** What really ran, minute by minute, from the receipts of the day. A water receipt has no name on it: the plan that stood at the end of the day knows whose hour it was. */
export function ran(receipts: { kind: string; start: string; end: string }[], plan: Half[]): Block[] {
  const seen: Record<string, number> = {};
  return receipts.flatMap((r) => {
    const from = min(r.start.slice(11, 16)), to = min(r.end.slice(11, 16));
    const who = r.kind === "water" ? plan.find((s) => s.farmer && min(s.start) <= from + 15 && from + 15 < min(s.start) + 30)?.farmer : r.kind;
    return who && to > from ? [{ key: `${who}-${(seen[who] = (seen[who] ?? -1) + 1)}`, from, to }] : [];
  });
}
export const whose = (key: string) => key.slice(0, key.lastIndexOf("-"));
export const short = (name?: string | null) => name?.split(" ")[0] ?? "";
export const MACHINE: Record<string, { cls: string; name: string; wheel?: boolean }> = {
  mill: { cls: "bg-sun", name: "Flour mill", wheel: true },
  chaff: { cls: "bg-chaff", name: "Chaff cutter", wheel: true },
  battery: { cls: "bg-leaf", name: "Batteries" },
};
