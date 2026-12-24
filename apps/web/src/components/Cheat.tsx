"use client";

import { useState } from "react";
import { Btn } from "@/components/ui";
import { fmt, postJSON } from "@/lib/api";
import type { LedgerRow } from "@/lib/types";

const FIELDS = [
  { key: "m3", label: "water, m³", more: 50 },
  { key: "amount_rs", label: "amount, ₹", more: 500 },
  { key: "kwh", label: "energy, kWh", more: 20 },
] as const;
type FieldKey = (typeof FIELDS)[number]["key"];

/** Change a receipt behind the back of the books, in the visitor's own village, and let the check find it. */
export function Cheat({ rows, onChanged }: { rows: LedgerRow[]; onChanged: () => void }) {
  const [id, setId] = useState("");
  const [field, setField] = useState<FieldKey>("m3");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null);
  const row = rows.find((r) => r.receipt_id === id) ?? rows[0];
  if (!row) return null;
  const f = FIELDS.find((x) => x.key === field) ?? FIELDS[0];
  const suggestion = String(Math.round((row[field] + f.more) * 10) / 10);

  const act = async (fn: () => Promise<string>) => {
    setBusy(true);
    try {
      setSaid({ ok: true, text: await fn() });
      onChanged();
    } catch (e) {
      setSaid({ ok: false, text: e instanceof Error ? e.message : "That did not work. Please try again." });
    } finally {
      setBusy(false);
    }
  };
  const change = () => act(async () => {
    const r = await postJSON<{ was: number; now: number }>("/api/ledger/tamper", { receipt_id: row.receipt_id, field, value: Number(value || suggestion) });
    return `${row.receipt_id} now says ${fmt.n(r.now, 1)} instead of ${fmt.n(r.was, 1)} (${f.label}). Now check the receipts.`;
  });
  const undo = () => act(async () => {
    const r = await postJSON<{ restored: number }>("/api/ledger/restore");
    return r.restored ? `${r.restored} ${r.restored === 1 ? "change was" : "changes were"} undone.` : "There was nothing to undo.";
  });

  const box = "h-10 rounded-lg border border-soil bg-paper px-2.5 text-[15px] text-ink";
  return (
    <div className="rounded-[20px] border border-soil bg-night-2 p-5" data-testid="cheat">
      <h3 className="text-[18px] font-semibold">Try to cheat</h3>
      <p className="mt-1 text-[15px] leading-relaxed text-fog">Change a receipt in the books themselves, the way a dishonest operator would. Only your own copy of the village changes.</p>
      <form className="mt-3 flex flex-wrap items-end gap-3 text-[14px]" onSubmit={(e) => { e.preventDefault(); void change(); }}>
        <label className="flex flex-col gap-1 text-fog">Receipt
          <select className={box} value={row.receipt_id} onChange={(e) => setId(e.target.value)}>{rows.map((r) => <option key={r.receipt_id}>{r.receipt_id}</option>)}</select>
        </label>
        <label className="flex flex-col gap-1 text-fog">What to change
          <select className={box} value={field} onChange={(e) => { setField(e.target.value as FieldKey); setValue(""); }}>{FIELDS.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</select>
        </label>
        <label className="flex flex-col gap-1 text-fog">New value (now {fmt.n(row[field], 1)})
          <input className={`${box} num w-32`} type="number" step="any" min="0" value={value} placeholder={suggestion} onChange={(e) => setValue(e.target.value)} />
        </label>
        <Btn type="submit" tone="fault" disabled={busy}>Change it</Btn>
        <Btn onClick={undo} disabled={busy}>Undo</Btn>
      </form>
      {said && <p role="status" className={`mt-3 text-[15px] ${said.ok ? "text-ink" : "text-fault"}`}>{said.text}</p>}
    </div>
  );
}
