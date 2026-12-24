"use client";

import { useCallback, useEffect, useState } from "react";
import { Motif } from "@/components/Art";
import { Mark } from "@/components/Shell";
import { ApiError, postJSON, type ServerEvent, useApi, useEvents } from "@/lib/api";
import { longDate, plain, spoken } from "@/lib/day";
import type { AgentReply, LedgerRow, Snapshot } from "@/lib/types";
import { deviceCode } from "@/lib/village";

type Me = { farmer_id: string; name: string; tenant: boolean; language: string; crop: string; stage: string; area_ha: number; need_m3: number };
type Booking = { id: string; farmer_id: string; slot_start: string | null; slot_end: string | null; m3: number; m3_delivered: number; price_rs: number; paid: boolean; status: string; running: boolean };
type CallReply = AgentReply & { session_id: string };

const LANGS: [string, string][] = [["en", "English"], ["hi", "हिन्दी"], ["mai", "मैथिली"], ["bho", "भोजपुरी"]];

/** A visitor's own phone, playing one farmer of the village on the main screen. */
export default function JoinPage() {
  const [me, setMe] = useState<Me | null>(null);
  const [no, setNo] = useState<"full" | "away" | null>(null);
  const [call, setCall] = useState<{ id: string; line: string; ask: boolean } | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [news, setNews] = useState<string | null>(null);
  const [trouble, setTrouble] = useState<string | null>(null);
  const { data: snap } = useApi<Snapshot>("/api/state", 2000);
  const { data: all, reload } = useApi<Booking[]>("/api/bookings", 2000);
  const { data: ledger } = useApi<{ rows: LedgerRow[] }>("/api/ledger?limit=60&kind=water", 4000);

  const join = useCallback(async (language: string) => {
    try {
      setMe(await postJSON<Me>("/api/village/join", { device: deviceCode(), language }));
      setNo(null);
    } catch (e) {
      setNo(e instanceof ApiError && e.status >= 400 && e.status < 500 ? "full" : "away");
    }
  }, []);
  useEffect(() => {
    const t = setTimeout(() => join("en"), 0);
    return () => clearTimeout(t);
  }, [join]);
  const onEvent = useCallback(
    (e: ServerEvent) => {
      if (e.kind === "callback" && me && (e as unknown as { farmer_id: string }).farmer_id === me.farmer_id) setNews(String((e as unknown as { text: string }).text));
      reload();
    },
    [me, reload],
  );
  useEvents(onEvent, ["callback", "plan", "receipt"]);

  const mine = all?.find((b) => b.farmer_id === me?.farmer_id && b.status !== "cancelled") ?? null;
  const receipts = (ledger?.rows ?? []).filter((r) => mine && r.booking_id === mine.id);
  const got = Math.max(mine?.m3_delivered ?? 0, receipts.reduce((a, r) => a + r.m3, 0));

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setTrouble(null);
    try {
      await fn();
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setCall(null); // the day began again on the main screen
      setTrouble(e instanceof ApiError && e.status > 0 && e.status < 500 ? e.message : "The village did not answer. Please try again in a moment.");
    } finally {
      setBusy(false);
      reload();
    }
  };
  const ring = () =>
    act(async () => {
      const r = await postJSON<CallReply>("/api/channels/ivr/missed_call", { farmer_id: me?.farmer_id });
      setCall({ id: r.session_id, line: r.reply, ask: !!r.pending });
    });
  const press = (dtmf: string) =>
    act(async () => {
      const r = await postJSON<CallReply>("/api/channels/ivr/say", { session_id: call?.id, dtmf });
      setCall({ id: call?.id ?? "", line: r.reply, ask: !!r.pending });
    });
  const pay = () =>
    act(async () => {
      const r = await postJSON<{ unlock_code: string }>("/api/tools/record_payment", { args: { booking_id: mine?.id, method: "upi", farmer_id: me?.farmer_id }, confirm: true });
      setCode(r.unlock_code);
    });

  if (no) {
    return (
      <Frame snap={snap}>
        <h1 className="h-lead">{no === "full" ? "The village is full today." : "The village is not answering."}</h1>
        <p className="mt-2 text-[16px] text-fog">{no === "full" ? "Every farmer who needs water has a player already. Ask for Reset on the main screen, then try again." : "The server cannot be reached from this phone just now. Check the network and try again."}</p>
        <button onClick={() => join("en")} className="mt-5 min-h-12 w-full rounded-full bg-sun text-[17px] font-semibold text-ink">Try again</button>
      </Frame>
    );
  }
  if (!me) return <Frame snap={snap}><p className="text-mist" role="status">Finding you a field…</p></Frame>;

  const done = mine && !mine.running && got > 0.5;
  return (
    <Frame snap={snap}>
      <div className="flex items-start gap-3">
        <Motif name="parrot" size={64} />
        <div>
          <p className="text-[14px] text-mist">For the next few minutes you are</p>
          <h1 className="font-display text-[30px] leading-tight">{me.name}</h1>
        </div>
      </div>
      <p className="mt-3 text-[16px] leading-relaxed text-fog">
        {me.tenant ? "You rent" : "You farm"} {Math.round(me.area_ha * 10000).toLocaleString("en-IN")} m² of {me.crop}. By its water balance the crop needs{" "}
        <b className="num font-semibold text-ink">{me.need_m3.toFixed(0)} m³</b> today. You own no pump.
      </p>
      <div className="mt-3 flex flex-wrap gap-1.5" role="group" aria-label="Language of the call">
        {LANGS.map(([k, label]) => (
          <button key={k} aria-pressed={me.language === k} disabled={!!mine || busy} onClick={() => { setCall(null); join(k); }}
            className={`min-h-10 rounded-full border px-3.5 text-[14px] ${me.language === k ? "border-ink bg-ink text-paper" : "border-soil text-fog"} disabled:opacity-60`}>
            {label}
          </button>
        ))}
      </div>

      <section aria-live="polite" className="mt-5">
        {trouble && <p role="alert" className="mb-3 rounded-[16px] border border-soil bg-night-2 p-4 text-[16px]">{trouble}</p>}
        {news && <p className="deva mb-3 rounded-[16px] border border-water-deep/40 bg-water/15 p-4 text-[16px]">Saathi called you: {me.language === "en" ? plain(news) : news}</p>}

        {!mine && !call && (
          <Step title="Give the pump a missed call" note="It costs the farmer nothing. The pump calls back.">
            <Big onClick={ring} disabled={busy}>{busy ? "Ringing…" : "Missed call"}</Big>
          </Step>
        )}
        {!mine && call && (
          <Step title="The pump calls back" note="Nothing is booked until you press 1.">
            <p className="deva rounded-[16px] bg-[#f1ecca] p-4 text-[17px] leading-relaxed" lang={me.language}>{me.language === "en" ? plain(call.line) : call.line}</p>
            {call.ask ? (
              <div className="mt-3 grid grid-cols-2 gap-3">
                <Big onClick={() => press("1")} disabled={busy}>1 · Yes, book</Big>
                <Big quiet onClick={() => press("2")} disabled={busy}>2 · No</Big>
              </div>
            ) : (
              <div className="mt-3"><Big onClick={ring} disabled={busy}>Call again</Big></div>
            )}
          </Step>
        )}
        {mine && !mine.paid && (
          <Step title={mine.slot_start ? `Booked: ${spoken(mine.slot_start)} to ${spoken(mine.slot_end ?? mine.slot_start)}` : "Booked: first sun tomorrow"} note="Test payment. No money moves.">
            <Big onClick={pay} disabled={busy}>Pay ₹{mine.price_rs.toFixed(0)}</Big>
          </Step>
        )}
        {mine && mine.paid && (
          <Step
            title={mine.running ? "Your water is running" : done ? "Your field is watered" : mine.slot_start ? `Paid. Your water runs ${spoken(mine.slot_start)} to ${spoken(mine.slot_end ?? mine.slot_start)}` : "Paid. Your water runs at first sun tomorrow"}
            note={mine.running || done ? undefined : "Look at the main screen: your slot is on the plan. Press Play there to run the day."}
          >
            <div className="rounded-[16px] border border-soil bg-paper p-4">
              <div className="num flex items-baseline justify-between"><span className="text-[34px] leading-none text-water-ink">{got.toFixed(1)}</span><span className="text-[15px] text-mist">of {mine.m3.toFixed(0)} m³</span></div>
              <div className="mt-3 h-3 overflow-hidden rounded-full bg-night-3" role="meter" aria-label="Water delivered" aria-valuemin={0} aria-valuemax={mine.m3} aria-valuenow={got}>
                <div className="h-full rounded-full bg-water-deep transition-[width] duration-700" style={{ width: `${Math.min(100, (got / mine.m3) * 100)}%` }} />
              </div>
              {code && <p className="num mt-3 text-[15px]">Unlock code <b className="tracking-[.12em]">{code.replace(/(\d{3})(?=\d)/g, "$1 ")}</b><span className="block text-[14px] text-mist">Works once, on this pump, even with no network.</span></p>}
              {receipts.map((r) => (
                <p key={r.receipt_id} className="num mt-3 border-t border-soil pt-3 text-[14px]">
                  Receipt {r.receipt_id}: {r.m3.toFixed(1)} m³, {r.kwh.toFixed(1)} kWh of sun, {spoken(r.start.slice(11, 16))} to {spoken(r.end.slice(11, 16))}
                  <span className="block truncate text-[14px] text-mist">sha-256 {r.hash.slice(0, 24)}…</span>
                </p>
              ))}
            </div>
          </Step>
        )}
      </section>
    </Frame>
  );
}

function Frame({ children, snap }: { children: React.ReactNode; snap: Snapshot | null }) {
  return (
    <div className="mx-auto flex min-h-dvh max-w-[460px] flex-col px-5 pb-8 pt-4">
      <header className="flex items-center gap-2 border-b border-soil pb-3">
        <Mark size={24} />
        <span className="font-display text-[20px]">SinchaiSlot</span>
        <span className="num ml-auto text-[15px] text-sun-ink" aria-label="Village time">{snap?.clock ?? "--:--"}</span>
      </header>
      <main className="flex-1 pt-5">{children}</main>
      <footer className="pt-8 text-[14px] text-mist">A made-up village on the real weather of {snap?.day ? longDate(snap.day) : "one day in 2024"}. The names are invented.</footer>
    </div>
  );
}

function Step({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <div>
      <h2 className="text-[20px] font-semibold leading-snug">{title}</h2>
      {note && <p className="mt-0.5 text-[14px] text-mist">{note}</p>}
      <div className="mt-3">{children}</div>
    </div>
  );
}

function Big({ children, onClick, disabled, quiet = false }: { children: React.ReactNode; onClick: () => void; disabled?: boolean; quiet?: boolean }) {
  return (
    <button onClick={onClick} disabled={disabled} className={`min-h-14 w-full rounded-full px-4 text-[18px] font-semibold disabled:opacity-60 ${quiet ? "border border-ink/30 text-ink" : "bg-sun text-ink"}`}>
      {children}
    </button>
  );
}
