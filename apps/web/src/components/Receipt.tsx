import { shortDate } from "@/lib/day";
import type { LedgerRow } from "@/lib/types";

const COUNTED_BY: Record<string, string> = {
  "flow-meter": "Counted by the water meter",
  "drive-estimate": "Counted by the Altivar drive, from its speed",
  "drive-energy": "Energy counted by the Altivar drive",
  "charger-energy": "Energy counted at the charger",
};

/** Rasid: one receipt, printed on paper. */
export function Receipt({ r, fresh = false, stamp = "verified", who, own = false }: { r: LedgerRow; who?: string; own?: boolean; fresh?: boolean; stamp?: "verified" | "pending" | "checking" | "changed" }) {
  const water = r.kind === "water";
  return (
    <article
      className={`paper perforated relative rounded-b-md pb-4 pl-6 pr-4 pt-5 shadow-[0_10px_30px_-12px_rgba(110,80,30,.22)] ${fresh ? "print-in" : ""}`}
      aria-label={`Receipt ${r.receipt_id}`}
    >
      <div className="flex items-baseline justify-between gap-2">
        <span className="font-display text-[22px]">Rasid</span>
        <span className="num text-[14px] opacity-70">{r.receipt_id}</span>
      </div>
      <div className="num mt-1 text-[14px] opacity-70">
        {shortDate(r.start)}, {r.start.slice(11, 16)} to {r.end.slice(11, 16)} · pump {r.pump_id}{who ? ` · ${who}` : ""}
      </div>
      <dl className="num mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-[14px]">
        {water ? (
          <>
            <dt className="opacity-70">Water</dt>
            <dd className="text-right font-medium">{r.m3.toFixed(1)} m³</dd>
          </>
        ) : (
          <>
            <dt className="opacity-70">{r.kind === "mill" ? "Flour mill" : r.kind === "chaff" ? "Chaff cutter" : "Battery packs"}</dt>
            <dd className="text-right font-medium">solar service</dd>
          </>
        )}
        <dt className="opacity-70">Solar energy</dt>
        <dd className="text-right">{r.kwh.toFixed(2)} kWh</dd>
        {water && (
          <>
            <dt className="opacity-70">Diesel not burned</dt>
            <dd className="text-right">{r.diesel_l_avoided.toFixed(2)} L</dd>
            <dt className="opacity-70">CO₂ avoided</dt>
            <dd className="text-right">{r.co2_kg_avoided.toFixed(2)} kg</dd>
          </>
        )}
        <dt className="opacity-70">Amount</dt>
        <dd className="text-right">₹{r.amount_rs.toFixed(0)}{own && r.amount_rs === 0 ? ", the pump owner's own field" : ""}</dd>
      </dl>
      <div className="mt-3 flex items-center justify-between border-t border-dashed border-ink/25 pt-2">
        <span className="num truncate text-[14px] opacity-70" title={`This seal: ${r.hash}. The one before: ${r.prev_hash}`}>Seal {r.hash.slice(0, 10)}</span>
        {stamp === "verified" ? (
          <span className="stamp-in ml-2 shrink-0 rotate-[-4deg] rounded border-2 border-[#1d8a37] px-1.5 text-[14px] font-semibold tracking-wider text-[#1d8a37]">AS WRITTEN</span>
        ) : stamp === "changed" ? (
          <span className="stamp-in ml-2 shrink-0 rotate-[-4deg] rounded border-2 border-fault px-1.5 text-[14px] font-semibold tracking-wider text-fault">CHANGED</span>
        ) : (
          <span className={`ml-2 shrink-0 rounded border border-dashed border-ink/30 px-1.5 text-[14px] tracking-wider text-ink/50 ${stamp === "checking" ? "animate-pulse" : ""}`}>{stamp === "checking" ? "CHECKING" : "SEALED"}</span>
        )}
      </div>
      <div className="mt-1 text-[14px] opacity-60">{COUNTED_BY[r.method] ?? r.method}
        {r.method === "flow-meter" && r.m3_drive != null && <>. The Altivar drive counted <span className="num whitespace-nowrap">{r.m3_drive.toFixed(1)} m³</span></>}</div>
    </article>
  );
}
