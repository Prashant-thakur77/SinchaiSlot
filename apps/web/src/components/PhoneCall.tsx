"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getSound, postJSON } from "@/lib/api";
import { base64, beep, canRecord, listen, openMic, play, ringback, ringtone, wake } from "@/lib/callSound";
import { CALL } from "@/lib/callWords";
import type { Lang } from "@/lib/crops";
import { plain } from "@/lib/day";
import { keysOf } from "@/lib/keys";
import type { AgentReply } from "@/lib/types";

type Turn = { who: "farmer" | "saathi" | "system"; text: string; en?: string | null; dtmf?: string | null };
type Reply = AgentReply & { session_id: string; transcript: Turn[]; heard?: string };
type Phase = "dialing" | "missed" | "ringing" | "live" | "over";
type Doing = "speaking" | "listening" | "thinking";
/** A call Saathi makes on its own, because a time has moved. It only tells something. */
export type News = { farmer_id: string; at: string; text: string; text_en?: string | null; language: string };

const wait = (ms: number, stop: AbortSignal) => new Promise<void>((done) => {
  const t = setTimeout(done, ms);
  stop.addEventListener("abort", () => { clearTimeout(t); done(); }, { once: true });
});

/**
 * The missed call as the farmer lives it: the pump's number rings and is cut, the farmer's own phone rings, and Saathi
 * talks and listens. Mount it from a press (after `wake()`); it calls `onEnd` when the phone is put down.
 */
export function PhoneCall({ farmerId, lang, news, onEnd, onTurn }: { farmerId: string; lang: Lang; news?: News; onEnd: () => void; onTurn?: (r: Reply) => void }) {
  const t = CALL[lang];
  const [phase, setPhase] = useState<Phase>(news ? "ringing" : "dialing");
  const [doing, setDoing] = useState<Doing>("speaking");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [asks, setAsks] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [secs, setSecs] = useState(0);
  const [level, setLevel] = useState(0);
  const [ears, setEars] = useState(false); // the microphone is open
  const session = useRef("");
  const mic = useRef<MediaStream | null>(null);
  const life = useRef<AbortController | null>(null); // the whole call
  const step = useRef<AbortController | null>(null); // what is being said or heard now; a key cuts it short
  const finish = useRef<AbortController | null>(null);
  const first = useRef<Promise<Reply> | null>(null);
  const opening = useRef<Promise<ArrayBuffer | null> | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const stopRing = useRef(() => {});
  const done = useRef(onEnd);
  const told = useRef(onTurn);
  useEffect(() => { done.current = onEnd; told.current = onTurn; }, [onEnd, onTurn]);

  /** The sound of one line. Without it the call goes on in writing, and says why. */
  const soundOf = useCallback(async (path: string) => {
    try {
      return await getSound(path);
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : null);
      return null;
    }
  }, []);
  const lineOf = useCallback((r: Reply) => soundOf(`/api/channels/ivr/${r.session_id}/voice/${r.transcript.findLastIndex((x) => x.who === "saathi")}`), [soundOf]);

  const over = useCallback(async () => {
    const l = life.current;
    if (!l || l.signal.aborted) return;
    setPhase("over");
    beep([480, 620], 0.35);
    mic.current?.getTracks().forEach((x) => x.stop());
    mic.current = null;
    await wait(1600, l.signal);
    if (!l.signal.aborted) done.current();
  }, []);

  /** Saathi says a line, then the farmer has the word, until the call is over. */
  const talk = useCallback(async (start: Reply, ready?: Promise<ArrayBuffer | null> | null) => {
    let r = start;
    let sound = ready;
    let silent = 0;
    const l = life.current!;
    while (!l.signal.aborted) {
      const now = new AbortController();
      step.current?.abort();
      step.current = now;
      l.signal.addEventListener("abort", () => now.abort(), { once: true });
      setTurns(r.transcript);
      setAsks(!!r.pending);
      setDoing("speaking");
      const audio = await (sound ?? lineOf(r));
      sound = null;
      if (now.signal.aborted) return;
      if (audio) await play(audio, now.signal).catch(() => {});
      else await wait(Math.min(9000, 1500 + (r.reply?.length ?? 0) * 55), now.signal); // time to read it
      if (now.signal.aborted) return;
      if (r.closed) return void over();
      let next: Reply | null = null;
      while (!next) {
        if (!mic.current) return setDoing("listening"); // only the keys are left
        setDoing("listening");
        finish.current = new AbortController();
        const said = await listen(mic.current, { stopped: now.signal, finish: finish.current.signal, level: setLevel }).catch(() => null);
        if (now.signal.aborted) return;
        if (said) {
          setDoing("thinking");
          try {
            const got = await postJSON<Reply>("/api/channels/ivr/hear", { session_id: session.current, audio_b64: await base64(said), mime: said.type });
            if (now.signal.aborted) return;
            if (got.heard) { next = { ...got, session_id: session.current }; setNote(null); }
          } catch (e) {
            if (now.signal.aborted) return;
            setNote(e instanceof ApiError ? e.message : null);
            if (e instanceof ApiError && e.status === 404) return void over();
            return setDoing("listening"); // the keys still work
          }
        }
        if (!next) {
          silent++;
          setNote(t.notHeard);
          if (silent >= 3) return void over();
          if (silent === 2) next = r; // says it once more
        }
      }
      if (next !== r) { silent = 0; told.current?.(next); }
      r = next;
    }
  }, [lineOf, over, t]);

  // Dial, ring twice, put down; then the farmer's own phone rings.
  useEffect(() => {
    const l = new AbortController();
    life.current = l;
    let quiet = () => {};
    const run = async () => {
      if (!news) {
        quiet = ringback();
        first.current = postJSON<Reply>("/api/channels/ivr/missed_call", { farmer_id: farmerId });
        opening.current = first.current.then((r) => lineOf(r)).catch(() => null); // ready before the farmer picks up
        await wait(3200, l.signal);
        quiet();
        if (l.signal.aborted) return;
        beep([480, 620], 0.25);
        setPhase("missed");
        await Promise.all([wait(2200, l.signal), first.current.catch((e) => { setNote(e instanceof ApiError ? e.message : t.failed); })]);
        if (l.signal.aborted) return;
      }
      setPhase("ringing");
      quiet = ringtone();
      l.signal.addEventListener("abort", quiet, { once: true });
    };
    // One tick later, so that a mount that is taken back at once (React does this while developing) places no call.
    const begin = setTimeout(run, 0);
    stopRing.current = () => quiet();
    return () => {
      clearTimeout(begin);
      quiet();
      l.abort();
      step.current?.abort();
      mic.current?.getTracks().forEach((x) => x.stop());
      mic.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one mount is one call
  }, []);

  useEffect(() => {
    if (phase !== "live") return;
    const i = setInterval(() => setSecs((s) => s + 1), 1000);
    return () => clearInterval(i);
  }, [phase]);
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }); }, [turns]);

  const accept = async () => {
    wake();
    stopRing.current();
    setNote(null);
    setPhase("live");
    const l = life.current!;
    if (news) {
      setTurns([{ who: "saathi", text: news.text, en: news.text_en }]);
      setDoing("speaking");
      const audio = await soundOf(`/api/channels/callbacks/voice?farmer_id=${news.farmer_id}&at=${encodeURIComponent(news.at)}`);
      if (audio) await play(audio, l.signal).catch(() => {});
      else await wait(8000, l.signal);
      return void over();
    }
    if (canRecord()) {
      try {
        const m = await openMic();
        if (l.signal.aborted) return m.getTracks().forEach((x) => x.stop());
        mic.current = m;
        setEars(true);
      } catch {
        setNote(t.noMic);
      }
    } else setNote(t.noMic);
    try {
      const r = await first.current!;
      session.current = r.session_id;
      await talk(r, opening.current);
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : t.failed);
      void over();
    }
  };
  const key = async (dtmf: string) => {
    if (phase !== "live" || news || !session.current || doing === "thinking") return;
    beep();
    step.current?.abort();
    setDoing("thinking");
    try {
      const r = await postJSON<Reply>("/api/channels/ivr/say", { session_id: session.current, dtmf });
      if (life.current?.signal.aborted) return;
      setNote(null);
      told.current?.(r);
      await talk({ ...r, session_id: session.current });
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : t.failed);
      setDoing("listening");
    }
  };

  const heard = turns.findLast((x) => x.who === "saathi");
  const named = asks ? keysOf(heard?.en ?? heard?.text) : [];
  const lit = asks && !named.length ? ["1", "2"] : named;
  const title = { dialing: t.dialing, missed: t.missed, ringing: t.incoming, live: `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`, over: t.over }[phase];

  return (
    <div role="dialog" aria-modal="true" aria-label={t.incoming} data-testid="call" data-phase={phase} data-doing={phase === "live" ? doing : undefined} lang={lang}
      className="fixed inset-0 z-50 flex justify-center bg-[#16281f] text-white">
      <div className="flex h-dvh w-full max-w-[460px] flex-col px-6 pb-[max(20px,env(safe-area-inset-bottom))] pt-8">
        <div className="text-center">
          <p className="num text-[15px] text-white/75" role="status">{title}</p>
          <p className="font-display mt-1 text-[30px] leading-tight">{t.saathi}</p>
          <p className="text-[15px] text-white/75">{phase === "missed" ? t.free : t.pump}</p>
        </div>

        {phase !== "live" && (
          <div className="grid flex-1 place-items-center">
            <div className={`grid h-32 w-32 place-items-center rounded-full bg-[#eba63a] text-ink ${phase === "ringing" ? "call-pulse" : ""}`} aria-hidden>
              <svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 005 5L15 13l5 2v4a2 2 0 01-2 2A16 16 0 013 6a2 2 0 012-2z" /></svg>
            </div>
          </div>
        )}

        {phase === "live" && (
          <>
            <div ref={box} className="deva mt-4 min-h-0 flex-1 space-y-3 overflow-y-auto text-[17px] leading-relaxed" aria-live="polite">
              {turns.filter((x) => x.who !== "system").map((x, i) => (
                <div key={i} className={x.who === "farmer" ? "ml-auto w-fit max-w-[85%] rounded-[16px] bg-[#d8e8bd] px-4 py-2 text-ink" : "max-w-[92%] rounded-[16px] bg-white/10 px-4 py-2"}>
                  {x.who === "farmer" && x.dtmf ? `${t.pressed} ${x.dtmf}` : x.text}
                  {x.who === "saathi" && x.en && x.en !== x.text && <span lang="en" className="mt-1 block text-[14px] leading-snug text-white/70">{plain(x.en)}</span>}
                </div>
              ))}
            </div>
            <div className="mt-3 flex min-h-14 items-center justify-center gap-3 text-[17px]">
              {doing === "listening" && ears ? (
                <button onClick={() => finish.current?.abort()} className="flex min-h-12 items-center gap-3 rounded-full bg-[#eba63a] px-5 font-semibold text-ink" style={{ boxShadow: `0 0 0 ${Math.round(level * 16)}px rgba(235,166,58,.35)` }}>
                  {t.speak}<span className="text-[14px] font-normal">{t.done}</span>
                </button>
              ) : <span className="text-white/80">{doing === "speaking" ? t.speaking : doing === "thinking" ? t.thinking : t.keys}</span>}
            </div>
          </>
        )}

        {note && <p role="alert" className="mt-2 rounded-[14px] bg-white/10 px-4 py-2 text-center text-[15px]">{note}</p>}

        {phase === "live" && !news && (
          <div className="mt-3 grid grid-cols-4 gap-2" role="group" aria-label={t.keypad}>
            {["1", "2", "3", "0"].map((k) => (
              <button key={k} onClick={() => key(k)} disabled={doing === "thinking"} className={`num min-h-12 rounded-full text-[20px] disabled:opacity-50 ${lit.includes(k) ? "bg-white font-semibold text-ink" : "bg-white/15"}`}>{k}</button>
            ))}
          </div>
        )}

        <div className="mt-5 flex justify-center gap-12">
          {phase !== "over" && <Round label={phase === "ringing" ? t.decline : t.hangUp} colour="#c33d2e" down onClick={() => { life.current?.abort(); done.current(); }} />}
          {phase === "ringing" && <Round label={t.accept} colour="#2f9e54" onClick={accept} />}
        </div>
      </div>
    </div>
  );
}

function Round({ label, colour, onClick, down = false }: { label: string; colour: string; onClick: () => void; down?: boolean }) {
  return (
    <button onClick={onClick} className="flex flex-col items-center gap-2 text-[15px]">
      <span className="grid h-[68px] w-[68px] place-items-center rounded-full" style={{ background: colour }} aria-hidden>
        <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" style={down ? { transform: "rotate(135deg)" } : undefined}><path d="M5 4h4l2 5-2.5 1.5a11 11 0 005 5L15 13l5 2v4a2 2 0 01-2 2A16 16 0 013 6a2 2 0 012-2z" /></svg>
      </span>
      {label}
    </button>
  );
}
