"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { PhoneCall } from "@/components/PhoneCall";
import { Shell } from "@/components/Shell";
import { Btn, ErrorNote, Panel } from "@/components/ui";
import { answers, ApiError, postJSON, type ServerEvent, useApi, useEvents, useNet, useNumbers } from "@/lib/api";
import { ToolList } from "@/components/ToolList";
import { TypeOut } from "@/components/TypeOut";
import { wake } from "@/lib/callSound";
import type { Lang } from "@/lib/crops";
import { plain, RAMESH } from "@/lib/day";
import { keysOf } from "@/lib/keys";
import { type Timed, toldLine } from "@/lib/told";
import { bringIntoView, useMedia } from "@/lib/screen";
import { TOUR, useTour } from "@/lib/tour";
import { useVoice } from "@/lib/voice";
import type { AgentReply } from "@/lib/types";

type Turn = { who: "farmer" | "saathi" | "system"; text: string; en?: string | null; dtmf?: string | null };
type Ring = { at: string; name: string; text: string; text_en?: string | null; language: string };
type Booked = Timed & { id: string; farmer_id: string; m3: number; price_rs: number; paid: boolean; finish_by: string | null };
type Farmer = { id: string; name: string; tenant: boolean; language: string; told_no?: boolean };
const LANG: Record<string, string> = { mai: "Maithili", hi: "Hindi", bho: "Bhojpuri", en: "English" };

/** What a farmer might say, and what it means. */
const QUICK: Record<string, [string, string][]> = {
  mai: [["हँ, बुक करू", "yes, book it"], ["नै", "no"], ["कतेक लागत?", "how much?"], ["हमर समय किएक बदलल?", "why did my time change?"], ["पंप बंद पड़ल अछि", "the pump has stopped"]],
  hi: [["हाँ", "yes"], ["नहीं", "no"], ["कितना लगेगा?", "how much?"], ["मेरी बुकिंग", "my booking"], ["पानी नहीं आ रहा", "no water is coming"]],
  bho: [["हाँ, कर दीं", "yes, do it"], ["ना", "no"], ["केतना लागी?", "how much?"], ["समय काहे बदलल?", "why did the time change?"]],
  en: [["yes", ""], ["no", ""], ["how much?", ""], ["my booking", ""]],
};

/** The same after a no, when Saathi offers to ask the owner of another pump. */
const QUICK_NO: Record<string, [string, string][]> = {
  mai: [["हँ, पुछू", "yes, ask"], ["दोसर पंप कहू", "tell me the other pumps"], ["नै", "no"]],
  hi: [["हाँ, पूछिए", "yes, ask"], ["दूसरा पंप बताइए", "tell me the other pumps"], ["नहीं", "no"]],
};

/** What waits while Saathi has asked something. */
const WAITS: Record<string, string> = {
  book_slot: "Waiting for confirmation of the booking. Nothing is done until the farmer says yes.",
  cancel_slot: "Waiting for confirmation of the cancellation. Nothing is done until the farmer says yes.",
  ask_seller: "Waiting for the farmer's yes. No owner is asked before that.",
  choose_seller: "Waiting for the farmer to choose a pump. No owner is asked before that.",
};

const NEEDS_SERVER = "The farmer phone needs the server, and it is not answering now. Please try again in a moment.";

export default function PhonePage() {
  const { data: village } = useApi<{ farmers: Farmer[]; refused?: string | null }>("/api/village");
  const nums = useNumbers();
  const diesel = useApi<Record<string, { value: number }>>("/api/constants").data?.diesel_water_rs_per_hour?.value;
  const [fid, setFid] = useState(RAMESH);
  const farmer = village?.farmers.find((f) => f.id === fid);
  const refused = village?.farmers.find((f) => (village.refused ? f.id === village.refused : f.told_no));
  const [call, setCall] = useState<{ session: string; turns: Turn[]; closed: boolean } | null>(null);
  const [last, setLast] = useState<AgentReply | null>(null);
  const [say, setSay] = useState("");
  const [wa, setWa] = useState<Turn[]>([]);
  const [waText, setWaText] = useState("");
  const [busy, setBusy] = useState(false);
  const { data: bookings, reload: reloadBookings } = useApi<Booked[]>("/api/bookings", 4000);
  const mine = bookings?.find((b) => b.farmer_id === fid && b.status !== "cancelled");
  const [codes, setCodes] = useState<Record<string, string>>({});
  const [callbacks, setCallbacks] = useState<Ring[]>([]);
  const [ringing, setRinging] = useState(false);
  const { data: voice } = useApi<{ on: boolean }>("/api/voice");
  const [spoken, setSpoken] = useState(false); // a call with a real voice fills the screen
  const [failed, setFailed] = useState<string | null>(null);
  const beside = useMedia("(min-width: 1024px)"); // room for the English next to the phone
  const away = useNet() !== "ok";
  const scroller = useRef<HTMLDivElement>(null);
  const newest = useRef<HTMLParagraphElement>(null);
  const screen = useRef<HTMLDivElement>(null);
  const follow = useRef(false); // the page may scroll to the answer for a few seconds after a press
  const { data: pastCalls } = useApi<Ring[]>("/api/channels/callbacks", 5000);
  const allCalls = [...callbacks, ...(pastCalls ?? []).filter((p) => !callbacks.some((c) => c.at === p.at && c.name === p.name))].slice(0, 12);

  const onEvent = useCallback((e: ServerEvent) => {
    if (e.kind !== "callback") return;
    const c = e as unknown as Ring;
    setCallbacks((x) => [c, ...x].slice(0, 12));
    setRinging(true);
    setTimeout(() => setRinging(false), 2000);
  }, []);
  useEvents(onEvent, ["callback"]);

  const heard = call?.turns.findLast((t) => t.who === "saathi");

  // As soon as the server answers again the sentence that it does not is gone, without another press.
  useEffect(() => {
    if (failed !== NEEDS_SERVER) return;
    const t = setInterval(async () => { if (await answers()) setFailed(null); }, 2500);
    return () => clearInterval(t);
  }, [failed]);

  // After every press: the newest line starts at the top of the little screen, and the page brings it, its English
  // and the next button between the bars.
  useEffect(() => {
    scroller.current?.scrollTo({ top: newest.current?.offsetTop ?? 0, behavior: "auto" });
    if (!call || !follow.current) return;
    const t = setTimeout(() => {
      const next = document.querySelector<HTMLElement>("[data-next]");
      if (screen.current && next) bringIntoView(screen.current, next);
      // The key that was pressed has let go of the keyboard: it goes on to what comes next.
      const at = document.activeElement;
      if (!at || at === document.body || at.closest("[data-phone]")) (next ?? screen.current)?.focus({ preventScroll: true });
    }, 60);
    return () => clearTimeout(t);
  }, [call, mine?.id, mine?.paid]);

  /** One press: busy while it runs, and a sentence if it did not work. */
  const press = async (what: () => Promise<void>) => {
    setBusy(true);
    setFailed(null);
    follow.current = true;
    try {
      await what();
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setCall(null); // the day began again in another window
      setFailed(e instanceof ApiError && e.status > 0 && e.status < 500 ? e.message : NEEDS_SERVER);
    } finally {
      setBusy(false);
      setTimeout(() => { follow.current = false; }, 5000);
    }
  };
  const choose = (id: string) => { setFid(id); setCall(null); setWa([]); setLast(null); setFailed(null); };
  // On the tour each stop has its farmer: the one who hears no comes with the button, the one who hears yes is chosen here.
  const tour = useTour();
  const wants = tour === null ? undefined : TOUR[tour].farmer;
  useEffect(() => {
    if (wants !== "yes") return;
    const t = setTimeout(() => choose(RAMESH), 0);
    return () => clearTimeout(t);
  }, [wants]);
  const missedCall = (id = fid) => press(async () => {
    const r = await postJSON<AgentReply & { session_id: string; transcript: Turn[] }>("/api/channels/ivr/missed_call", { farmer_id: id });
    setCall({ session: r.session_id, turns: r.transcript, closed: false });
    setLast(r);
  });
  const answer = (text: string | null, dtmf: string | null = null) => press(async () => {
    if (!call) return;
    const r = await postJSON<AgentReply & { transcript: Turn[] }>("/api/channels/ivr/say", { session_id: call.session, text, dtmf });
    setCall({ session: call.session, turns: r.transcript, closed: !!r.closed });
    setLast(r);
    setSay("");
    reloadBookings();
  });
  const pay = (b: Booked) => press(async () => {
    const r = await postJSON<{ unlock_code: string }>("/api/tools/record_payment", { args: { booking_id: b.id, method: "upi", farmer_id: b.farmer_id }, confirm: true });
    setCodes((c) => ({ ...c, [b.id]: r.unlock_code }));
    reloadBookings();
  });
  const sendWa = (text: string) => press(async () => {
    if (!text.trim()) return;
    const r = await postJSON<AgentReply & { transcript: Turn[] }>("/api/channels/whatsapp", { farmer_id: fid, text });
    setWa(r.transcript.map((t) => ({ who: t.who, text: t.text, en: t.en })));
    setLast(r);
    setWaText("");
  });

  const lang = farmer?.language ?? "hi";
  const { canSpeak, canListen, speak, hush, listen } = useVoice(lang);
  const [aloud, setAloud] = useState(false);
  const [hearing, setHearing] = useState<string | null>(null);
  const lastLine = call?.turns.filter((t) => t.who === "saathi").at(-1)?.text;
  useEffect(() => {
    if (aloud && lastLine) speak(lastLine);
  }, [aloud, lastLine, speak]);
  useEffect(() => hush, [hush]);
  const talk = () => {
    hush();
    setHearing("Listening…");
    listen((t) => answer(t), (err) => setHearing(err === "not-allowed" ? "The browser blocked the microphone." : err ? "Did not catch that. Try again or type." : null));
  };
  const first = farmer?.name.split(" ")[0] ?? "The farmer";
  const on = !!call && !call.closed;
  const asking = on && !!last?.pending; // Saathi waits for an answer
  const named = asking ? keysOf(heard?.en ?? heard?.text) : [];
  const keys = asking && !named.length ? ["1", "2"] : named; // the keys that count now
  const asked = last?.tool_calls.some((c) => c.tool === "ask_seller" && !c.error && (c.confirmed || !c.needs_confirmation));
  const quick = (last?.pending?.tool === "ask_seller" && QUICK_NO[lang]) || QUICK[lang] || QUICK.hi;

  // What was said, in English, and the next thing to press. On a wide screen it stands beside the phone, on a small one inside it.
  const talkBox = (
    <div className="flex flex-col gap-3 text-ink" data-testid="talk" data-phone>
      {!call && beside && (
        <p className="max-w-[46ch] text-[17px] leading-relaxed text-fog">
          Press <b className="font-semibold text-ink">Missed call</b>. It costs {first} nothing: Saathi calls back in {LANG[lang] ?? "their language"}, and the English stands here.
        </p>
      )}
      {heard?.en && (
        <p className={`leading-relaxed ${beside ? "text-[17px]" : "text-[15px] leading-snug"}`} aria-live="polite">
          <span className="block text-[14px] opacity-70">In English</span>
          {plain(heard.en)}
        </p>
      )}
      {asked && (
        <p data-next tabIndex={-1} className={`rounded-[14px] border border-ink/20 bg-[#fffdf7] p-3 outline-none ${beside ? "text-[16px]" : "text-[15px]"}`}>
          The operator now asks the owner of that pump, and Saathi rings {first} with the answer. <Link href="/mitra" className="underline underline-offset-4">Answer it in the operator app</Link>
        </p>
      )}
      {mine && (
        <div className="rounded-[14px] border border-ink/20 bg-[#fffdf7] p-3" aria-live="polite">
          <p className="text-[15px] font-semibold" data-testid="times">{first}: {toldLine(mine)}.</p>
          {mine.finish_by && <p className="text-[14px] opacity-80">The whole field by {new Date(mine.finish_by).toLocaleDateString("en-IN", { day: "numeric", month: "long" })}.</p>}
          {mine.paid ? (
            <p data-next={asking ? undefined : true} tabIndex={-1} className="num mt-1 text-[15px] outline-none">
              {mine.price_rs > 0 ? `Paid ₹${mine.price_rs.toFixed(0)}.` : "Their own field: nothing to pay."} {codes[mine.id] ? <>Unlock code <b>{codes[mine.id]}</b>.</> : mine.status === "completed" ? "The receipt is on the Receipts page." : "The pump runs at this time."}
            </p>
          ) : (
            <>
              <p className="mt-0.5 text-[14px] opacity-80">The pump runs only for a paid booking. No real money moves here.</p>
              <button data-next={asking ? undefined : true} onClick={() => pay(mine)} disabled={busy} className="mt-2 min-h-11 w-full rounded-full bg-[#eba63a] text-[16px] font-semibold text-ink disabled:opacity-60">Pay ₹{mine.price_rs.toFixed(0)} by UPI (test)</button>
            </>
          )}
        </div>
      )}
    </div>
  );
  const keypad = (
    <div className="mt-2 grid grid-cols-3 gap-1.5" role="group" aria-label="Keypad">
      {["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"].map((k) => (
        <button key={k} data-next={k === keys[0] ? true : undefined} disabled={!on || busy} onClick={() => answer(null, k)} className={`num rounded-md py-2 text-[16px] disabled:opacity-50 ${keys.includes(k) ? "lit bg-[#f1ecca] font-semibold text-ink" : "bg-[#305542] text-white"}`}>
          {k}
        </button>
      ))}
    </div>
  );

  return (
    <Shell title="Farmer phone">
      {spoken && (
        <PhoneCall farmerId={fid} lang={(lang in LANG ? lang : "hi") as Lang} onEnd={() => { setSpoken(false); reloadBookings(); }}
          onTurn={(r) => { setCall({ session: r.session_id, turns: r.transcript, closed: !!r.closed }); setLast(r); reloadBookings(); }} />
      )}
      {voice?.on && (
        <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2">
          <button onClick={() => { wake(); hush(); setCall(null); setLast(null); setSpoken(true); }} disabled={busy || away} className="min-h-12 rounded-full bg-sun px-6 text-[17px] font-semibold text-ink disabled:opacity-60">
            Call the pump with your voice
          </button>
          <span className="max-w-[52ch] text-[15px] text-fog">Your phone rings back and {first} talks with Saathi in {LANG[lang] ?? "Hindi"}. Voice by Sarvam AI; what you say is sent there to be written down.</span>
        </div>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2 text-[15px]">
        <label className="flex min-w-0 max-w-full items-center gap-2">
          Farmer
          <select value={fid} onChange={(e) => choose(e.target.value)} className="min-h-10 min-w-0 flex-1 rounded border border-soil bg-night-2 px-2">
            {(village?.farmers ?? []).map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}{f.tenant ? " (tenant)" : ""} · {LANG[f.language] ?? f.language}
              </option>
            ))}
          </select>
        </label>
        {refused && (
          <button data-aim="no" disabled={busy || away} onClick={() => { choose(refused.id); missedCall(refused.id); }} className="min-h-11 rounded-full border border-ink/30 px-4 text-[15px] hover:bg-night-3 disabled:opacity-50">
            Ring as {refused.name.split(" ")[0]}, who hears no
          </button>
        )}
        <span className="text-[14px] text-mist">The phone line is simulated. Prices are those of the village in 2016 to 2018{diesel ? `: ₹${diesel} an hour for a hired diesel pump` : ""}.</span>
      </div>
      {failed ? <div className="mb-4 max-w-[700px]"><ErrorNote error={failed} /></div> : away && <p role="status" className="mb-4 max-w-[700px] rounded-md bg-sun/25 px-3 py-2 text-[15px]">{NEEDS_SERVER}</p>}

      <div className="grid gap-x-8 gap-y-5 lg:grid-cols-[300px_minmax(0,1fr)] xl:grid-cols-[300px_minmax(0,1fr)_minmax(0,1fr)]">
        {/* Feature phone */}
        <div className="mx-auto w-full max-w-[320px] lg:max-w-none">
          <div data-phone className={`device flex flex-col rounded-[36px] border-[10px] border-ink bg-[#3f6a52] p-3 shadow-[0_18px_40px_-18px_rgba(110,80,30,.5)] ${ringing ? "ringing" : ""}`}>
            <div ref={screen} tabIndex={-1} className="rounded-[10px] outline-none bg-[#f1ecca] p-2 text-ink">
              <div className="flex justify-between text-[14px] opacity-70">
                <span>4G</span>
                <span>{on ? "On call" : "Idle"}</span>
              </div>
              <div ref={scroller} className={`deva relative mt-1 space-y-2 overflow-y-auto text-[15px] leading-snug ${call ? "h-[clamp(132px,24svh,220px)] lg:h-[230px]" : "h-[150px] lg:h-[230px]"}`} aria-live="polite" lang={lang}>
                {!call && (
                  <p className="pt-6 text-center lg:pt-14" lang="en">
                    {farmer?.name ?? "…"}
                    <br />
                    <span className="text-[14px] opacity-70">Give a missed call to the pump number. It is free; Saathi calls back.</span>
                  </p>
                )}
                {call?.turns.map((t, i) => (
                  <p key={i} ref={t === heard ? newest : undefined} lang={t.who === "system" ? "en" : undefined} className={t.who === "farmer" ? "text-right font-medium" : t.who === "system" ? "text-center text-[14px] opacity-60" : ""}>
                    {t.who === "farmer" && t.dtmf ? <span lang="en">Pressed {t.dtmf}</span> : t.who === "saathi" && i === call.turns.length - 1 ? <TypeOut key={t.text} text={t.text} /> : t.text}
                  </p>
                ))}
              </div>
              {!beside && (heard || mine) && <div className="mt-2 border-t border-ink/20 pt-2">{talkBox}</div>}
            </div>
            <div className={`mt-3 grid grid-cols-2 gap-2 ${on ? "max-lg:order-2" : ""}`}>
              <button data-aim="call" onClick={() => missedCall()} disabled={busy} className="min-h-11 rounded-full bg-water text-[15px] font-medium text-ink disabled:opacity-50">
                Missed call
              </button>
              <button onClick={() => { hush(); setCall(null); setLast(null); }} className="min-h-11 rounded-full bg-[#284636] text-[15px] font-medium text-white">
                Hang up
              </button>
            </div>
            {keypad}
          </div>
        </div>

        {/* The English, the next press and the other ways to answer */}
        <div className="mx-auto flex w-full min-w-0 max-w-[320px] flex-col gap-4 lg:max-w-none">
          {beside && talkBox}
          <section aria-labelledby="own-words" className={beside ? "border-t border-soil pt-4" : ""}>
            <h2 id="own-words" className="text-[17px] font-semibold">Answer in {first}&apos;s own words</h2>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {quick.map(([q, means]) => (
                <button key={q} disabled={!on || busy} onClick={() => answer(q)} className="deva min-h-10 rounded-full border border-soil px-3 py-1 text-[15px] text-fog hover:bg-night-2 disabled:text-mist disabled:opacity-80">
                  <span lang={lang}>{q}</span>{means && <span className="ml-1.5 text-[14px] text-mist">{means}</span>}
                </button>
              ))}
            </div>
            <form
              className="mt-3 flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (say.trim()) answer(say);
              }}
            >
              <input value={say} onChange={(e) => setSay(e.target.value)} disabled={!on} placeholder="Or type what the farmer says" aria-label="Farmer speaks" className="deva min-h-11 min-w-0 flex-1 rounded-md border border-soil bg-night-2 px-3 text-[15px]" />
              <Btn type="submit" disabled={!on || busy}>Say</Btn>
            </form>
            <div className="mt-2 flex flex-wrap gap-2 empty:hidden">
              {canSpeak && <button type="button" aria-pressed={aloud} onClick={() => { if (aloud) hush(); setAloud(!aloud); }} className={`min-h-10 rounded-full border px-4 text-[15px] ${aloud ? "border-ink bg-ink text-paper" : "border-soil text-fog hover:bg-night-2"}`}>{aloud ? "Voice is on" : "Hear Saathi"}</button>}
              {canListen && <button type="button" onClick={talk} disabled={!on || busy || hearing === "Listening…"} className="min-h-10 rounded-full border border-soil px-4 text-[15px] text-fog hover:bg-night-2 disabled:text-mist">Speak</button>}
            </div>
            {hearing && <p role="status" className="mt-1 text-[14px] text-mist">{hearing}</p>}
            {(canListen || canSpeak) && <p className="mt-1.5 max-w-[56ch] text-[14px] text-mist">The voice is your own browser&apos;s. {lang === "mai" || lang === "bho" ? "Browsers have no Maithili or Bhojpuri voice, so a Hindi one reads it. " : ""}{canListen ? "“Speak” may send your voice to your browser's maker to turn it into text." : ""}</p>}
          </section>
        </div>

        {/* What Saathi did */}
        <div className="flex min-w-0 flex-col gap-4 lg:col-span-2 xl:col-span-1">
          <Panel title="What Saathi did">
            {!last && <p className="text-[15px] text-fog">Every step is written down here. Anything that spends money or water waits for the farmer&apos;s yes.</p>}
            {last && (
              <div className="flex flex-col gap-3">
                {last.pending && (
                  <p className="rounded-md border border-sun/60 bg-sun/10 px-3 py-2 text-[15px] text-sun-ink">
                    {WAITS[last.pending.tool] ?? "Waiting for the farmer's answer. Nothing is done before that."}
                  </p>
                )}
                <ToolList calls={last.tool_calls} />
                <Link href="/trace" className="self-start text-[14px] text-water-ink underline underline-offset-4">Every step with its details</Link>
              </div>
            )}
          </Panel>
          <Panel title="Calls from Saathi">
            {allCalls.length === 0 && <p className="text-[15px] text-fog">None yet. Press “Go to the cloud”{beside ? " at the top" : " in the menu"}: times move, and Saathi calls every farmer who has paid.</p>}
            <ul className="flex flex-col divide-y divide-soil">
              {allCalls.map((c, i) => (
                <li key={i} className="py-2.5 text-[15px] first:pt-0 last:pb-0">
                  <div className="num text-[14px] text-mist">{c.at} · {c.name}</div>
                  <div>{plain(c.text_en ?? c.text)}</div>
                  {c.text_en && c.language !== "en" && <div className="deva mt-1 text-[14px] text-mist" lang={c.language}>{c.text}</div>}
                </li>
              ))}
            </ul>
          </Panel>
          <p className="text-[14px] leading-relaxed text-mist">
            Saathi knows the words farmers use, in Maithili, Bhojpuri, Hindi and English. It needs no internet for that, so it works on a weak line.
            {nums?.nlu_latency && ` Reply time: ${nums.nlu_latency.text}.`}
          </p>
        </div>
      </div>

      {/* WhatsApp */}
      <section aria-labelledby="wa" className="mt-10 grid items-center gap-x-10 gap-y-5 border-t border-soil pt-8 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="max-w-[56ch]">
          <h2 id="wa" className="text-[24px] font-semibold leading-tight">The same Saathi on WhatsApp</h2>
          <p className="mt-2 text-[16px] leading-relaxed text-fog">For a farmer with a smartphone: the same questions, the same price, the same yes before anything is booked. This chat is simulated too.</p>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {(QUICK[lang] ?? QUICK.hi).slice(2).map(([q, means]) => (
              <button key={q} disabled={busy} onClick={() => sendWa(q)} className="deva min-h-10 rounded-full border border-soil px-3 py-1 text-[15px] text-fog hover:bg-night-2 disabled:opacity-60">
                <span lang={lang}>{q}</span>{means && <span className="ml-1.5 text-[14px] text-mist">{means}</span>}
              </button>
            ))}
          </div>
        </div>
        <div className="mx-auto flex h-[420px] w-full max-w-[340px] flex-col overflow-hidden rounded-[28px] border-[8px] border-ink bg-night-3">
          <div className="flex items-center gap-2 border-b border-soil bg-paper px-3 py-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-sun font-display text-ink">स</div>
            <div className="text-[15px] font-medium">SinchaiSlot Saathi</div>
          </div>
          <div className="deva flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto p-3 text-[15px]" lang={lang} aria-live="polite">
            {wa.length === 0 && <p className="m-auto max-w-[22ch] text-center text-[14px] text-mist" lang="en">Send one of the questions, or write your own.</p>}
            {wa.map((t, i) => (
              <div key={i} className={`max-w-[85%] rounded-lg px-2.5 py-1.5 ${t.who === "farmer" ? "self-end bg-[#d8e8bd]" : "self-start bg-paper"}`}>
                {t.text}
                {t.en && <span lang="en" className="mt-1 block border-t border-soil pt-1 text-[14px] text-mist">{plain(t.en)}</span>}
              </div>
            ))}
          </div>
          <form className="flex gap-2 border-t border-soil bg-paper p-2" onSubmit={(e) => { e.preventDefault(); void sendWa(waText); }}>
            <input value={waText} onChange={(e) => setWaText(e.target.value)} placeholder="Message" aria-label="WhatsApp message" className="deva min-h-10 min-w-0 flex-1 rounded-full border border-soil bg-night px-3 text-[15px] outline-none" />
            <button type="submit" disabled={busy} className="rounded-full bg-sun px-4 text-[15px] text-ink">Send</button>
          </form>
        </div>
      </section>
    </Shell>
  );
}
