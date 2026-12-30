"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Motif } from "@/components/Art";
import { type News, PhoneCall } from "@/components/PhoneCall";
import { Mark } from "@/components/Shell";
import { ApiError, postJSON, useApi, useEvents } from "@/lib/api";
import { wake } from "@/lib/callSound";
import { cropName, type Lang } from "@/lib/crops";
import { longDate, plain, spoken } from "@/lib/day";
import { JOIN, put, type Words } from "@/lib/joinWords";
import { keysOf } from "@/lib/keys";
import { inHindi } from "@/lib/names";
import { bringCloud, usePlaying } from "@/lib/play";
import { useTour } from "@/lib/tour";
import type { AgentReply, LedgerRow, Snapshot } from "@/lib/types";
import { deviceCode } from "@/lib/village";
import { useVoice } from "@/lib/voice";

type Me = { farmer_id: string; name: string; tenant: boolean; language: string; crop: string; stage: string; area_ha: number; need_m3: number };
type Booking = { id: string; farmer_id: string; slot_start: string | null; slot_end: string | null; m3: number; m3_delivered: number; price_rs: number; paid: boolean; status: string; running: boolean };
type Turn = { who: string; text: string; en?: string | null };
type CallReply = AgentReply & { session_id: string; transcript?: Turn[] };

const LANGS: [Lang, string][] = [["en", "English"], ["hi", "हिन्दी"], ["mai", "मैथिली"], ["bho", "भोजपुरी"]];

const DAY = "2024-02-24"; // the demo day, until the server has said it

/** A visitor's own phone, playing one farmer of the village on the main screen. */
export function Join({ katthaPerHa }: { katthaPerHa: number }) {
  const [me, setMe] = useState<Me | null>(null);
  const [lang, setLang] = useState<Lang>("en");
  const [no, setNo] = useState<"full" | "away" | null>(null);
  const [call, setCall] = useState<{ id: string; line: string; en: string; ask: boolean } | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [trouble, setTrouble] = useState<string | null>(null);
  const [fresh, setFresh] = useState(false); // the day began again while this phone was in it
  const { data: snap, reload: reloadDay } = useApi<Snapshot>("/api/state", 2000);
  const { data: all, reload } = useApi<Booking[]>("/api/bookings", 2000);
  const { data: ledger } = useApi<{ rows: LedgerRow[] }>("/api/ledger?limit=60&kind=water", 4000);
  const { data: voice } = useApi<{ on: boolean }>("/api/voice"); // with a voice the call rings and talks; without one it is read
  const [line, setLine] = useState<{ news?: News } | null>(null); // the phone is in use
  const playing = usePlaying(snap?.clock);
  const touring = useTour() !== null;
  const t = JOIN[lang];

  const join = useCallback(async (language: Lang) => {
    setLang(language);
    try {
      setMe(await postJSON<Me>("/api/village/join", { device: deviceCode(), language }));
      setNo(null);
    } catch (e) {
      setNo(e instanceof ApiError && e.status >= 400 && e.status < 500 ? "full" : "away");
    }
  }, []);
  useEffect(() => {
    const first = setTimeout(() => join("en"), 0);
    return () => clearTimeout(first);
  }, [join]);

  // A clock that goes back is the first day once more: the village has forgotten this phone, so it asks for its farmer again.
  const last = useRef("");
  const clock = snap ? `${snap.day} ${snap.clock}` : "";
  useEffect(() => {
    const back = !!clock && clock < last.current;
    if (clock) last.current = clock;
    if (!back) return;
    const again = setTimeout(() => { setCall(null); setCode(null); setTrouble(null); setFresh(true); void join(lang); }, 0);
    return () => clearTimeout(again);
  }, [clock, join, lang]);

  // The calls to this farmer come with the state of the day, so a phone that slept or lost the stream finds them too.
  useEvents(useCallback(() => { reload(); reloadDay(); }, [reload, reloadDay]), ["callback", "plan", "receipt"]);
  const calls = (snap?.callbacks ?? []).filter((c) => c.farmer_id === me?.farmer_id);
  const news = calls.at(-1);
  const ring = news ? `${news.at} ${news.text}` : "";
  useEffect(() => {
    if (!ring || !voice || sessionStorage.getItem("rang") === ring) return; // a page that is opened again does not ring again
    sessionStorage.setItem("rang", ring);
    if (!voice.on || !news) return void navigator.vibrate?.([350, 200, 350, 200, 350]);
    const t = setTimeout(() => setLine((l) => l ?? { news }), 0); // a farmer who is on the phone already reads it below
    return () => clearTimeout(t);
  }, [ring, voice, news]);
  const { canSpeak, speak, hush } = useVoice(news?.language ?? lang);
  useEffect(() => hush, [hush]);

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
      setTrouble(e instanceof ApiError && e.status > 0 && e.status < 500 ? e.message : t.trouble);
    } finally {
      setBusy(false);
      reload();
      reloadDay();
    }
  };
  const heard = (r: CallReply, id: string) => setCall({ id, line: r.reply, en: r.transcript?.at(-1)?.en ?? r.reply, ask: !!r.pending });
  const missedCall = () => {
    if (voice?.on) {
      wake();
      setFresh(false);
      return setLine({});
    }
    void act(async () => {
      setFresh(false);
      const r = await postJSON<CallReply>("/api/channels/ivr/missed_call", { farmer_id: me?.farmer_id });
      heard(r, r.session_id);
    });
  };
  const press = (dtmf: string) =>
    act(async () => {
      const id = call?.id ?? "";
      heard(await postJSON<CallReply>("/api/channels/ivr/say", { session_id: id, dtmf }), id);
    });
  const pay = () =>
    act(async () => {
      const r = await postJSON<{ unlock_code: string }>("/api/tools/record_payment", { args: { booking_id: mine?.id, method: "upi", farmer_id: me?.farmer_id }, confirm: true });
      setCode(r.unlock_code);
    });

  if (no) {
    return (
      <Frame snap={snap} t={t} lang={lang} touring={touring}>
        <h1 className="h-lead">{no === "full" ? t.full : t.away}</h1>
        <p className="mt-2 text-[16px] text-fog">{no === "full" ? t.fullNote : t.awayNote}</p>
        <button onClick={() => join(lang)} className="mt-5 min-h-12 w-full rounded-full bg-sun text-[17px] font-semibold text-ink">{t.retry}</button>
      </Frame>
    );
  }
  if (!me) return <Frame snap={snap} t={t} lang={lang} touring={touring}><p className="text-mist" role="status">{t.finding}</p></Frame>;

  const done = mine && !mine.running && got > 0.5 && got > mine.m3 * 0.95;
  const time = { from: spoken(mine?.slot_start ?? "00:00"), to: spoken(mine?.slot_end ?? mine?.slot_start ?? "00:00") };
  const said = (c: { text: string }) => (lang === "en" ? plain(c.text) : c.text);
  const label: Record<string, string> = { "1": t.yes, "2": t.no, "3": t.part, "0": t.nobody };
  const keys = call?.ask ? keysOf(call.en) : [];
  return (
    <Frame snap={snap} t={t} lang={lang} touring={touring}>
      {line && <PhoneCall farmerId={me.farmer_id} lang={lang} news={line.news} onTurn={() => { reload(); }} onEnd={() => { setLine(null); reload(); reloadDay(); }} />}
      <div className="flex items-start gap-3">
        <Motif name="parrot" size={64} />
        <div>
          <p className="text-[14px] text-mist">{t.youAre}</p>
          <h1 className="font-display text-[30px] leading-tight">{lang === "en" ? me.name : inHindi(me.name)}</h1>
        </div>
      </div>
      <p className="mt-3 text-[16px] leading-relaxed text-fog" data-testid="field">
        {put(me.tenant ? t.rent : t.own, { k: Math.round(me.area_ha * katthaPerHa), crop: cropName(me.crop, lang) })} {put(t.need, { m3: me.need_m3.toFixed(0) })}
      </p>
      <div className="mt-3 flex flex-wrap gap-1.5" role="group" aria-label={t.language}>
        {LANGS.map(([k, name]) => (
          <button key={k} lang={k} aria-pressed={lang === k} disabled={busy} onClick={() => { if (!mine) setCall(null); void join(k); }}
            className={`min-h-10 rounded-full border px-3.5 text-[14px] ${lang === k ? "border-ink bg-ink text-paper" : "border-soil text-fog"} disabled:opacity-60`}>
            {name}
          </button>
        ))}
      </div>

      <section aria-live="polite" className="mt-5">
        {trouble && <p role="alert" className="mb-3 rounded-[16px] border border-soil bg-night-2 p-4 text-[16px]">{trouble}</p>}
        {fresh && !mine && !call && <p role="status" className="mb-3 rounded-[16px] bg-sun/25 p-4 text-[16px]">{t.newDay}</p>}
        {news && (
          <div key={ring} data-testid="ring" className="mb-4 rounded-[20px] border-[3px] border-ink bg-water/25 p-4">
            <p className="flex items-center gap-3 text-[20px] font-semibold"><span className="ringing inline-block" aria-hidden><Handset /></span>{done ? t.called : t.calls}</p>
            <p className="deva mt-2 text-[19px] leading-relaxed" lang={news.language}>{said(news)}</p>
            {lang !== "en" && news.text_en && <p className="mt-1.5 text-[14px] text-fog" lang="en">{plain(news.text_en)}</p>}
            {(voice?.on || canSpeak) && <button onClick={() => { if (!voice?.on) return speak(news.text); wake(); setLine({ news }); }} className="mt-3 min-h-11 rounded-full border border-ink/40 px-5 text-[16px]">{t.hear}</button>}
            {calls.length > 1 && <p className="mt-3 border-t border-ink/20 pt-2 text-[15px] text-fog">{t.earlier}, {spoken(calls.at(-2)!.at)}: <span className="deva" lang={calls.at(-2)!.language}>{said(calls.at(-2)!)}</span></p>}
          </div>
        )}

        {!mine && !call && (
          <Step title={t.missedHead} note={t.missedNote}>
            <Big onClick={missedCall} disabled={busy}>{busy ? t.ringing : t.missed}</Big>
          </Step>
        )}
        {!mine && call && (
          <Step title={t.back} note={t.backNote}>
            <p className="deva rounded-[16px] bg-[#f1ecca] p-4 text-[17px] leading-relaxed" lang={lang}>{lang === "en" ? plain(call.line) : call.line}</p>
            {call.ask ? (
              <div className="mt-3 grid grid-cols-2 gap-3">
                {(keys.length ? keys : ["1", "2"]).map((k) => <Big key={k} quiet={k !== "1"} onClick={() => press(k)} disabled={busy}>{keys.includes("0") && k !== "0" ? k : label[k] ?? k}</Big>)}
              </div>
            ) : (
              <div className="mt-3"><Big onClick={missedCall} disabled={busy}>{t.again}</Big></div>
            )}
          </Step>
        )}
        {mine && !mine.paid && (
          <Step title={mine.slot_start ? put(t.booked, time) : t.tomorrow} note={t.payNote}>
            <Big onClick={pay} disabled={busy}>{put(t.pay, { rs: mine.price_rs.toFixed(0) })}</Big>
          </Step>
        )}
        {mine && mine.paid && (
          <Step title={mine.running ? t.running : done ? t.done : mine.slot_start ? put(t.paid, time) : t.paidTomorrow}>
            {!snap?.cloud_applied && !news && (
              <div className="mb-4 rounded-[16px] bg-sun/25 p-4">
                <p className="text-[16px] leading-snug">{t.next}</p>
                <button onClick={() => act(() => bringCloud(snap))} disabled={busy || !!playing} className="mt-3 min-h-12 w-full rounded-full bg-ink px-4 text-[17px] font-medium text-paper disabled:opacity-70">{playing ? t.playing : t.cloud}</button>
                <p className="mt-2 text-[14px] text-fog">{t.keep}</p>
              </div>
            )}
            <div className="rounded-[16px] border border-soil bg-paper p-4">
              <div className="num flex items-baseline justify-between"><span className="text-[34px] leading-none text-water-ink">{got.toFixed(1)}</span><span className="text-[15px] text-mist">{put(t.of, { m3: mine.m3.toFixed(0) })}</span></div>
              <div className="mt-3 h-3 overflow-hidden rounded-full bg-night-3" role="meter" aria-label={t.given} aria-valuemin={0} aria-valuemax={mine.m3} aria-valuenow={got}>
                <div className="h-full rounded-full bg-water-deep transition-[width] duration-700" style={{ width: `${Math.min(100, (got / mine.m3) * 100)}%` }} />
              </div>
              {code && <p className="num mt-3 text-[15px]">{t.unlock} <b className="tracking-[.12em]">{code.replace(/(\d{3})(?=\d)/g, "$1 ")}</b><span className="block text-[14px] text-mist">{t.unlockNote}</span></p>}
              {receipts.map((r) => (
                <p key={r.receipt_id} className="num mt-3 border-t border-soil pt-3 text-[14px]">
                  {put(t.receipt, { id: r.receipt_id, m3: r.m3.toFixed(1), kwh: r.kwh.toFixed(1), from: spoken(r.start.slice(11, 16)), to: spoken(r.end.slice(11, 16)) })}
                </p>
              ))}
            </div>
          </Step>
        )}
      </section>
    </Frame>
  );
}

function Frame({ children, snap, t, lang, touring }: { children: React.ReactNode; snap: Snapshot | null; t: Words; lang: Lang; touring: boolean }) {
  return (
    <div lang={lang} className="mx-auto flex min-h-dvh max-w-[460px] flex-col px-5 pb-8 pt-4">
      <header className="flex items-center gap-2 border-b border-soil pb-3">
        <Mark size={24} />
        <span className="font-display text-[20px]">SinchaiSlot</span>
        {touring && <Link href="/twin#your-phone" className="ml-2 text-[14px] underline underline-offset-4">{t.tour}</Link>}
        <span className="num ml-auto text-[15px] text-sun-ink" aria-label={t.time}>{snap?.clock ? spoken(snap.clock) : "--:--"}</span>
      </header>
      <main className="flex-1 pt-5">{children}</main>
      <footer className="pt-8 text-[14px] text-mist">{put(t.foot, { day: lang === "en" ? longDate(snap?.day ?? DAY) : new Date(`${snap?.day ?? DAY}T12:00:00`).toLocaleDateString("hi-IN", { day: "numeric", month: "long", year: "numeric" }) })}</footer>
    </div>
  );
}

const Handset = () => (
  <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 005 5L15 13l5 2v4a2 2 0 01-2 2A16 16 0 013 6a2 2 0 012-2z" /></svg>
);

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
