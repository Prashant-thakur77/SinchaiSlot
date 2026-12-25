"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Ask } from "@/components/Ask";
import { fmt, OPERATOR_TOKEN, postJSON, useApi, useNet } from "@/lib/api";
import { cropName } from "@/lib/crops";
import { faultInWords } from "@/lib/faults";
import { inHindi } from "@/lib/names";

type Booking = { id: string; pump_id: string; farmer_id: string; farmer: string; tenant: boolean; crop: string | null; slot_start: string | null; slot_end: string | null; m3: number; m3_delivered: number; price_rs: number; status: string; paid: boolean; channel: string; booked_by?: string | null; kattha: number | null; place: { m: number; way: string } | null };
type Cash = { paid_rs: number; due_rs: number; bookings: number; saur_mitra_share_rs: number };
type Budget = { season: string; season_cap_m3: number; used_m3: number; used_fraction: number; alert: boolean };
type Drive = { state: string; fault: string | null; fault_name: string | null; freq_hz: number; power_kw: number; held?: boolean; stood_since?: string | null; note?: { what: "pump_low_sun" | "stop_not_seen" | "controller_idle" | "controller_runs_on"; until: string | null } | null };
type Issue = { id: number; farmer?: string | null; booking_id?: string | null; kind: string; note: string; status: string; at: string; ask?: AskOwner | null };
/** The owner of another pump whom the operator asks for a farmer who heard no; free is null until there is an answer. */
type AskOwner = { seller: string; hours: number; price_rs: number; free: boolean | null };
/** A field that heard a no. The last three are missing in answers that were saved before the server gave them. */
type ToldNo = { plot_id: string; farmer: string; pump_id: string; kattha: number; need_by: string; crop?: string; at?: string | null; outcome?: string };
type Offer = { eligible: boolean; pay_now_rs: number; after_harvest_rs: number; fee_rs: number; due: string | null; reason_hi: string; reason_en: string };
type SoilRes = { taw_mm_per_m: number; taw_basis: string; texture_hi: string | null; irrigate_when_depleted_mm: number; default_irrigate_when_depleted_mm: number; interval_change: number; ratings: Record<string, string | null>; ph_class: string | null; flags: { en: string; hi: string }[]; card: Record<string, number | string | null> };
type Diag = { step?: number; of?: number; instruction_en: string; instruction_hi: string | null; done: boolean };

const T = {
  hi: { today: "आज", cash: "पैसा", alerts: "अलर्ट", fix: "मरम्मत", water: "पानी", collect: "नकद लिया", paid: "भुगतान हो गया", noSlot: "आज समय नहीं", confirm: "पक्का करें", cancel: "रहने दें", code: "कोड", due: "बाकी", got: "जमा", share: "आपका हिस्सा", offline: "इंटरनेट नहीं है: पिछला डेटा दिखा रहे हैं", away: "सर्वर जवाब नहीं दे रहा: पिछला डेटा दिखा रहे हैं", nofault: "ड्राइव ठीक चल रहा है", start: "मरम्मत शुरू करें", next: "हो गया, आगे", reset: "ड्राइव रीसेट करें", budget: "भूजल की सीमा", fault: "ख़राबी", back: "साइट पर वापस", noIssues: "कोई शिकायत नहीं।", toldNo: "आज जिन्हें मना किया", toldNoNote: "जगह खाली होते ही उस पहले किसान को फ़ोन जाता है जिसका पूरा खेत भर सके।", toldAt: "{at} बजे बताया", latest: "पानी {day} तक चाहिए", bookedBy: "किसने बुक किया?", unknown: "पता नहीं", states: { held: "रुकी है", fault: "ख़राबी", running: "चल रही है", ready: "तैयार" }, was: "पहले", sample: "यह नमूने का कार्ड है।", m3: "घन मीटर", rs: "₹", tenant: "बटाईदार", lang: "English", issues: "शिकायतें", harvest: "आधा अभी, बाकी फ़सल के बाद", later: "फ़सल के बाद", soil: "मिट्टी", askTitle: "दूसरे पंप वाले से पूछें", askFor: "{farmer} के खेत के लिए: {hours} घंटे, लगभग ₹{rs}, सीधे {seller} को।", canCome: "आएँगे", cannotCome: "नहीं आ सकते", comes: "{farmer} को फ़ोन कर दिया: {seller} आएँगे।", comesNot: "{farmer} को फ़ोन कर दिया: {seller} नहीं आ सकते।", nextOne: "अगला पंप {next} का बताया है।", notSent: "जवाब नहीं पहुँचा। फिर दबाएँ।", scan: "नमूना कार्ड पढ़ें", upload: "कार्ड की फ़ोटो लें", farmerPick: "किसान", useCard: "खेत पर लागू करें", applied: "लागू हो गया", water_every: "पानी तब दें जब इतना सूखे", manual: "फ़ोटो नहीं पढ़ी जा सकी: मान हाथ से भरें", board: "पंप पर लगाने का बोर्ड छापें", stop: "मशीन रोकें", held: "मशीन रुकी है", heldSince: "{at} से रुकी है।", heldNote: "अपने आप नहीं चलेगी, अगले किसान के लिए भी नहीं। जिनका पानी बाकी है, उन्हें फ़ोन कर दिया है।", again: "फिर चालू करें", againAsk: "क्या सब लोग मशीन से दूर हैं और ढक्कन बंद है?", againYes: "हाँ, चालू करें", missed: "बात मशीन तक नहीं पहुँची। पंप का लाल बटन दबाएँ।", notes: { pump_low_sun: "धूप कम है। पंप {at} तक रुका है, फिर अपने आप चलेगा।", stop_not_seen: "चक्की और कुट्टी मशीन तब तक बंद रहेंगी जब तक लाल बटन एक बार जाँचा न जाए: दबाएँ, बाहर खींचें, फिर चालू करें।", controller_idle: "पंप को चलने को कहा गया, पर वह बिजली नहीं ले रहा। पुराने कंट्रोलर की स्क्रीन देखें।", controller_runs_on: "पंप को रुकने को कहा गया, पर वह अब भी बिजली ले रहा है। ताले वाला स्विच बंद करें और हमें फ़ोन करें।" } },
  en: { today: "Today", cash: "Cash", alerts: "Alerts", fix: "Repair", water: "water", collect: "Cash received", paid: "Paid", noSlot: "no slot today", confirm: "Confirm", cancel: "Cancel", code: "Code", due: "Due", got: "Collected", share: "Your share", offline: "Offline: showing the last saved data", away: "The server is not answering: showing the last saved data", nofault: "Drive is running normally", start: "Start the guided fix", next: "Done, next", reset: "Reset the drive", budget: "Groundwater limit", fault: "Fault", back: "Back to the site", noIssues: "No complaints.", toldNo: "Told no today", toldNoNote: "When a place becomes free, the first one whose whole field can be filled is called.", toldAt: "told at {at}", latest: "needs water by {day}", bookedBy: "Who booked?", unknown: "Not known", states: { held: "Stopped", fault: "Fault", running: "Running", ready: "Ready" }, was: "was", sample: "This is a sample card.", m3: "m³", rs: "₹", tenant: "tenant", lang: "हिंदी", issues: "Complaints", harvest: "Half now, rest after harvest", later: "after harvest", soil: "Soil", askTitle: "Ask the owner of another pump", askFor: "For the field of {farmer}: {hours} hours, about ₹{rs}, paid to {seller}.", canCome: "Can come", cannotCome: "Cannot come", comes: "{farmer} was called: {seller} is coming.", comesNot: "{farmer} was called: {seller} cannot come.", nextOne: "Saathi named the next pump, that of {next}.", notSent: "The answer did not get through. Press again.", scan: "Read the sample card", upload: "Photograph a card", farmerPick: "Farmer", useCard: "Apply to the plot", applied: "Applied", water_every: "Water when the root zone has dried by", manual: "Photo could not be read: type the values", board: "Print the board for the pump house", stop: "Stop the machine", held: "The machine is stopped", heldSince: "Stopped since {at}.", heldNote: "It will not start by itself, not even for the next farmer. Whoever is waiting for water has been called.", again: "Start it again", againAsk: "Is everybody away from the machine and the cover closed?", againYes: "Yes, start it", missed: "The machine did not get this. Press the red button at the pump.", notes: { pump_low_sun: "Too little sun. The pump rests until {at} and then tries again by itself.", stop_not_seen: "The mill and the cutter stay off until the red button has been tried once: press it, pull it out, then start again.", controller_idle: "The pump was told to run and takes no power. Look at the display of the old controller.", controller_runs_on: "The pump was told to stop and still takes power. Turn off the switch with the padlock and call us." } },
};

const WAY_HI: Record<string, string> = { north: "उत्तर", "north-east": "उत्तर-पूरब", east: "पूरब", "south-east": "दक्खिन-पूरब", south: "दक्खिन", "south-west": "दक्खिन-पश्चिम", west: "पश्चिम", "north-west": "उत्तर-पश्चिम" };
/** Where the field lies, seen from the pump, so that the right one gets the water. */
const placed = (p: { m: number; way: string }, hi: boolean) => (hi ? `पंप से ${p.m} मीटर ${WAY_HI[p.way] ?? p.way}` : `${p.m} m ${p.way} of the pump`);
/** The way a booking came in. */
const CHANNEL: Record<string, [string, string]> = { ivr: ["मिस्ड कॉल", "missed call"], whatsapp: ["व्हाट्सऐप", "WhatsApp"], mitra: ["ऑपरेटर", "through the operator"], ussd: ["यूएसएसडी", "USSD"], api: ["ऐप", "app"] };
const ISSUE: Record<string, [string, string]> = {
  no_water: ["पानी नहीं आ रहा", "No water"], low_flow: ["पानी कम आ रहा है", "Little water"], leak: ["पाइप से पानी रिस रहा है", "A leak"], payment: ["पैसे की बात", "About a payment"],
  field: ["खेत की नाप", "The size of a field"], overcharge: ["ज़्यादा पैसे माँगे", "Asked for more money"], other: ["दूसरी बात", "Something else"],
  ask_pump: ["दूसरे पंप वाले से पूछना है", "Ask another pump's owner"], short_water: ["खेत में पूरा पानी नहीं पहुँचा", "The field did not get all its water"], machine: ["मशीन की शिकायत", "About the machine"], crop: ["फ़सल खराब हुई", "The crop was damaged"],
};
const OUTCOME: Record<string, [string, string]> = {
  "no water yet": ["जगह का इंतज़ार", "Waiting for a place"], "called back": ["जगह मिली, फ़ोन किया", "Called, a place is free"], "solar water": ["सोलर पंप से पानी", "Has a place now"], "other pump": ["दूसरे पंप से पानी", "Another pump comes"], "asked other": ["दूसरे पंप वाले से पूछ रहे हैं", "Asking another pump"],
};
const BOOKED_BY: Record<string, [string, string]> = {
  woman: ["किसान, महिला", "The farmer, a woman"], man: ["किसान, पुरुष", "The farmer, a man"], wife: ["पत्नी", "Wife"], mother: ["माँ", "Mother"], daughter: ["बेटी", "Daughter"], sister: ["बहन", "Sister"],
  husband: ["पति", "Husband"], father: ["पिता", "Father"], son: ["बेटा", "Son"], brother: ["भाई", "Brother"],
};
const CARD: Record<string, [string, string]> = {
  texture: ["मिट्टी की किस्म", "Kind of soil"], ph: ["पीएच", "pH"], ec_dsm: ["खारापन", "Salt (EC)"], oc_pct: ["जैविक कार्बन, %", "Organic carbon, %"], n_kg_ha: ["नाइट्रोजन", "Nitrogen"], p_kg_ha: ["फ़ॉस्फ़ोरस", "Phosphorus"], k_kg_ha: ["पोटाश", "Potash"],
};
const ICON: Record<string, string> = {
  today: "M12 4v2M12 18v2M4 12h2M18 12h2M6.3 6.3l1.4 1.4M16.3 16.3l1.4 1.4M6.3 17.7l1.4-1.4M16.3 7.7l1.4-1.4M12 9a3 3 0 100 6 3 3 0 000-6z",
  cash: "M4 7h16v10H4zM12 10a2 2 0 100 4 2 2 0 000-4zM7 10v4M17 10v4",
  alerts: "M12 4l9 16H3zM12 10v4M12 17v.5",
  fix: "M14 6a4 4 0 01-5 5L4 16l2 2 5-5a4 4 0 005-5l-2 2-2-2z",
  soil: "M3 15c3-2 6-2 9 0s6 2 9 0M3 19c3-2 6-2 9 0s6 2 9 0M12 4v7M9 7l3-3 3 3",
  drop: "M12 3c3 4 6 7 6 10a6 6 0 01-12 0c0-3 3-6 6-10z",
};
function Icon({ d, className = "h-5 w-5" }: { d: string; className?: string }) {
  return <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={d} /></svg>;
}

export default function MitraPage() {
  const [lang, setLang] = useState<"hi" | "en">("hi");
  const t = T[lang];
  const pick = (both?: [string, string]) => both?.[lang === "hi" ? 0 : 1];
  const called = (name: string) => (lang === "hi" ? inHindi(name) : name);
  const [tab, setTab] = useState<"today" | "cash" | "alerts" | "fix" | "soil">("today");
  const { data: allBookings, reload } = useApi<Booking[]>("/api/bookings", 4000);
  const bookings = useMemo(() => allBookings?.filter((b) => (b.pump_id ?? "P1") === "P1"), [allBookings]);
  const { data: budget } = useApi<Budget>("/api/budget", 8000);
  const { data: drive, reload: reloadDrive } = useApi<Drive>("/api/drive", 3000);
  const { data: snap } = useApi<{ clock: string; told_no?: ToldNo[] }>("/api/state", 3000);
  const { data: issues, reload: reloadIssues } = useApi<Issue[]>("/api/issues", 4000);
  const toldNo = (snap?.told_no ?? []).filter((x) => x.pump_id === "P1");
  const [cashBook, setCashBook] = useState<Cash | null>(null);
  const [confirm, setConfirm] = useState<Booking | null>(null);
  const [codes, setCodes] = useState<Record<string, string>>({});
  const [diag, setDiag] = useState<Diag | null>(null);
  const [step, setStep] = useState(0);
  const [online, setOnline] = useState(true);
  const net = useNet();
  const [offer, setOffer] = useState<Offer | null>(null);
  const [askStart, setAskStart] = useState(false);
  const [sending, setSending] = useState(false);
  const [missed, setMissed] = useState(false);
  const [answered, setAnswered] = useState<Record<number, { free: boolean; next: string | null }>>({});
  const [notSent, setNotSent] = useState<number | null>(null);
  const [laterNote, setLaterNote] = useState<Record<string, string>>({});
  const [soilFarmer, setSoilFarmer] = useState("H01");
  const [card, setCard] = useState<Record<string, number | string | null> | null>(null);
  const [cardLabel, setCardLabel] = useState<string | null>(null);
  const [soil, setSoil] = useState<SoilRes | null>(null);

  useEffect(() => {
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js", { scope: "/mitra" }).catch(() => {});
    const on = () => setOnline(navigator.onLine);
    on();
    window.addEventListener("online", on);
    window.addEventListener("offline", on);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", on);
    };
  }, []);
  useEffect(() => {
    postJSON<Cash>("/api/tools/cash_book", { args: {} }, OPERATOR_TOKEN).then(setCashBook).catch(() => {});
  }, [bookings]);

  const collect = async (b: Booking) => {
    const r = await postJSON<{ unlock_code: string }>("/api/tools/record_payment", { args: { booking_id: b.id, method: "cash" }, confirm: true }, OPERATOR_TOKEN);
    setCodes((c) => ({ ...c, [b.id]: r.unlock_code }));
    setConfirm(null);
    reload();
  };
  const bookedBy = async (b: Booking, who: string) => {
    await postJSON("/api/tools/who_booked", { args: { booking_id: b.id, booked_by: who || null } }, OPERATOR_TOKEN).catch(() => {});
    reload();
  };
  const answerFor = async (i: Issue, free: boolean) => {
    setSending(true);
    setNotSent(null);
    try {
      const r = await postJSON<{ next: { name: string } | null }>("/api/tools/seller_answer", { args: { issue_id: i.id, free }, confirm: true }, OPERATOR_TOKEN);
      setAnswered((a) => ({ ...a, [i.id]: { free, next: r.next?.name ?? null } }));
      await reloadIssues();
    } catch {
      setNotSent(i.id);
    } finally {
      setSending(false);
    }
  };
  const openConfirm = async (b: Booking) => {
    setConfirm(b);
    setOffer(null);
    if (!b.tenant) return;
    try {
      setOffer(await postJSON<Offer>("/api/tools/harvest_offer", { args: { booking_id: b.id } }, OPERATOR_TOKEN));
    } catch {}
  };
  const payLater = async (b: Booking) => {
    const r = await postJSON<{ unlock_code: string; after_harvest_rs: number; fee_rs: number; due: string }>(
      "/api/tools/pay_after_harvest", { args: { booking_id: b.id }, confirm: true }, OPERATOR_TOKEN);
    setCodes((c) => ({ ...c, [b.id]: r.unlock_code }));
    setLaterNote((n) => ({ ...n, [b.id]: `₹${(r.after_harvest_rs + r.fee_rs).toFixed(0)} ${r.due.slice(8, 10)}/${r.due.slice(5, 7)}` }));
    setConfirm(null);
    reload();
  };
  const readCard = async (file?: File) => {
    setSoil(null);
    let body: Record<string, unknown> = { sample: true };
    if (file) {
      const b64 = await new Promise<string>((res) => {
        const fr = new FileReader();
        fr.onload = () => res(String(fr.result));
        fr.readAsDataURL(file);
      });
      body = { image_b64: b64, media_type: file.type || "image/jpeg" };
    }
    const r = await postJSON<{ card: Record<string, number | string | null> | null; label: string; provider?: string; needs_manual_entry?: boolean }>("/api/soil-card/read", body);
    setCardLabel(r.needs_manual_entry ? t.manual : r.provider === "sample" ? t.sample : r.label);
    setCard(r.card ?? { texture: null, ph: null, ec_dsm: null, oc_pct: null, n_kg_ha: null, p_kg_ha: null, k_kg_ha: null });
  };
  const applyCard = async () => {
    if (!card) return;
    const args = Object.fromEntries(Object.entries(card).map(([k, v]) => [k, v === "" ? null : v]));
    setSoil(await postJSON<SoilRes>("/api/tools/apply_soil_card", { args: { ...args, farmer_id: soilFarmer } }, OPERATOR_TOKEN));
  };
  const ask = async (k: number) => {
    const r = await postJSON<{ diagnosis: Diag }>("/api/agents/copilot", { text: `${drive?.fault ?? ""} fault`, session_id: "mitra", step: k });
    setDiag(r.diagnosis);
    setStep(k);
  };
  const machine = async (what: "stop" | "reset") => {
    setSending(true);
    setMissed(false);
    try {
      await postJSON(`/api/drive/${what}`);
      await reloadDrive();
    } catch {
      setMissed(true); // the button at the pump works without any network
    } finally {
      setAskStart(false);
      setSending(false);
    }
  };
  const faultName = drive?.fault ? faultInWords(drive.fault, lang === "hi") ?? drive.fault_name ?? "" : "";
  const state = drive?.held ? "held" : drive?.fault ? "fault" : drive?.state === "operation_enabled" ? "running" : "ready";
  const alerts = [
    ...(drive?.held ? [{ k: "held", text: `${t.held} (${drive.stood_since ?? ""})`, red: true }] : []),
    ...(drive?.fault ? [{ k: "fault", text: `${t.fault} ${drive.fault}: ${faultName}`, red: true }] : []),
    ...(drive?.note ? [{ k: "note", text: t.notes[drive.note.what].replace("{at}", drive.note.until ?? ""), red: drive.note.what !== "pump_low_sun" }] : []),
    ...(budget ? [{ k: "budget", text: `${t.budget}: ${Math.round(budget.used_fraction * 100)}% (${fmt.n(budget.used_m3)} / ${fmt.n(budget.season_cap_m3)} ${t.m3})`, red: budget.alert }] : []),
  ];

  const asks = (issues ?? []).filter((i) => i.ask && (i.status === "open" || answered[i.id]));
  /** One owner to ask, with the two answers, or what the farmer was told. */
  const askCard = (i: Issue) => {
    const a = i.ask!;
    const free = answered[i.id]?.free ?? a.free;
    const put = (s: string) => s.replace("{farmer}", called(i.farmer ?? "")).replace("{seller}", called(a.seller)).replace("{hours}", fmt.n(a.hours, Number.isInteger(a.hours) ? 0 : 1)).replace("{rs}", fmt.n(a.price_rs, 0));
    return (
      <div key={i.id} className={`deva rounded-2xl border-2 bg-night-2 p-4 text-[16px] ${free === null ? "border-sun" : "border-soil"}`}>
        <b className="block text-[18px] font-semibold">{called(a.seller)}</b>
        <p className="mt-0.5">{put(t.askFor)}</p>
        {free === null ? (
          <div className="mt-3 grid grid-cols-2 gap-3">
            <button onClick={() => answerFor(i, true)} disabled={sending} className="min-h-12 rounded-xl bg-leaf-ink text-[17px] font-semibold text-white disabled:opacity-60">{t.canCome}</button>
            <button onClick={() => answerFor(i, false)} disabled={sending} className="min-h-12 rounded-xl border-2 border-ink/50 text-[17px] font-semibold disabled:opacity-60">{t.cannotCome}</button>
          </div>
        ) : (
          <p role="status" className="mt-3 rounded-xl bg-leaf/20 px-3 py-2.5 font-medium text-leaf-ink">
            ✓ {put(free ? t.comes : t.comesNot)}{answered[i.id]?.next && ` ${t.nextOne.replace("{next}", called(answered[i.id].next!))}`}
          </p>
        )}
        {notSent === i.id && <p role="alert" className="mt-2 text-[15px] font-semibold text-fault">{t.notSent}</p>}
      </div>
    );
  };

  return (
    <div className="mitra min-h-dvh md:bg-paper-2 md:py-6" lang={lang}>
    <div className="relative mx-auto min-h-dvh max-w-md bg-paper pb-44 md:min-h-[860px] md:overflow-hidden md:rounded-[32px] md:shadow-2xl">
      <Link href="/twin" className="deva flex min-h-11 items-center gap-2 px-4 text-[15px] text-water-ink underline-offset-4 hover:underline"><span aria-hidden>←</span>{t.back}</Link>
      <header className="sticky top-0 z-10 flex items-center justify-between gap-2 border-b border-ink/10 bg-paper/95 px-4 pb-3 pt-1 backdrop-blur">
        <div className="min-w-0">
          <h1 className="deva text-[20px] font-semibold leading-tight">{called("Sunita Kumari")}</h1>
          <div className="deva text-[14px] text-fog">{lang === "hi" ? "ऑपरेटर · पंप P1" : "Operator · Pump P1"}</div>
        </div>
        <div className="flex items-center gap-2">
          {drive && <span data-testid="machine" className={`deva whitespace-nowrap rounded-full px-3 py-1 text-[15px] font-semibold text-white ${state === "held" || state === "fault" ? "bg-fault" : "bg-leaf-ink"}`}>{t.states[state]}</span>}
          <button onClick={() => setLang(lang === "hi" ? "en" : "hi")} className="min-h-10 rounded-full border border-ink/20 px-3 text-[15px]">
            {t.lang}
          </button>
        </div>
      </header>
      {(!online || net !== "ok") && <div role="status" className="deva bg-sun px-4 py-2 text-[14px] text-ink">{online ? t.away : t.offline}</div>}

      <main className="mx-auto flex max-w-xl flex-col gap-3 p-4">
        {tab === "today" && drive?.state === "operation_enabled" && (() => {
          const clock = snap?.clock ?? "";
          const now = (bookings ?? []).find((b) => b.slot_start && b.slot_end && b.slot_start <= clock && clock < b.slot_end);
          return (
            <section aria-live="polite" className="overflow-hidden rounded-2xl bg-water-ink p-4 text-white">
              <div className="deva text-[14px] opacity-80">{lang === "hi" ? "अभी चल रहा है" : "Running now"} · <span className="num">{clock}</span></div>
              <div className="deva mt-1 text-[20px] font-semibold">{now ? called(now.farmer) : lang === "hi" ? "चक्की / बैटरी" : "Mill / batteries"}</div>
              <div className="num mt-2 flex gap-4 text-[15px]"><span>{drive.freq_hz.toFixed(0)} Hz</span><span>{drive.power_kw.toFixed(2)} kW</span>{now && <span>{now.m3_delivered.toFixed(0)}/{now.m3.toFixed(0)} {t.m3}</span>}</div>
              {now && (
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/20" aria-hidden>
                  <div className="h-full rounded-full bg-white transition-[width] duration-700" style={{ width: `${Math.min(100, (now.m3_delivered / Math.max(1, now.m3)) * 100)}%` }} />
                </div>
              )}
            </section>
          );
        })()}
        {tab === "today" && drive?.held && (
          <section aria-live="assertive" className="rounded-2xl border-2 border-fault bg-night-2 p-4">
            <h2 className="deva text-[20px] font-semibold text-fault">{t.held}</h2>
            <p className="deva mt-1 text-[15px]">
              {drive.stood_since && <b className="font-semibold">{t.heldSince.replace("{at}", drive.stood_since)} </b>}
              {t.heldNote}
            </p>
          </section>
        )}
        {tab === "today" && asks.length > 0 && (
          <section data-testid="asks" className="flex flex-col gap-3">
            <h2 className="deva text-[17px] font-semibold">{t.askTitle}</h2>
            {asks.map(askCard)}
          </section>
        )}
        {tab === "today" &&
          (bookings ?? []).map((b) => (
            <article key={b.id} className="rounded-2xl border border-soil bg-night-2 p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="deva text-[18px] font-semibold">{called(b.farmer)}</div>
                  <div className="text-[14px] text-fog">
                    <b className="font-semibold text-ink">{b.kattha !== null && `${b.kattha} ${lang === "hi" ? "कट्ठा" : "kattha"} `}{cropName(b.crop, lang)}</b> {b.tenant ? `· ${t.tenant}` : ""} · {pick(CHANNEL[b.channel]) ?? b.channel}
                  </div>
                  {b.place && <div className="num text-[14px] text-fog">{placed(b.place, lang === "hi")}</div>}
                </div>
                <div className="num text-right text-[22px] font-semibold text-water-ink">{b.slot_start ? `${b.slot_start}–${b.slot_end}` : <span className="deva text-[14px] opacity-60">{t.noSlot}</span>}</div>
              </div>
              <div className="num mt-2 flex items-center gap-4 text-[15px]">
                <span className="flex items-center gap-1 text-water-ink"><Icon d={ICON.drop} className="h-4 w-4" /> <span className="text-ink">{b.m3_delivered.toFixed(0)}/{b.m3.toFixed(0)} {t.m3}</span></span>
                <span>₹{b.price_rs.toFixed(0)}</span>
              </div>
              <div className="mt-3">
                {b.paid ? (
                  <div className="deva rounded-xl bg-leaf/20 px-3 py-2.5 text-[15px] font-medium text-leaf-ink">
                    ✓ {t.paid}
                    {codes[b.id] && <span className="num ml-2">{t.code} {codes[b.id]}</span>}
                    {laterNote[b.id] && <span className="num ml-2 text-[14px] opacity-80">· {t.later} {laterNote[b.id]}</span>}
                  </div>
                ) : (
                  <button onClick={() => openConfirm(b)} className="deva min-h-12 w-full rounded-xl bg-ink text-[17px] font-semibold text-paper">
                    {t.collect} ₹{b.price_rs.toFixed(0)}
                  </button>
                )}
              </div>
              <label className="deva mt-2 flex items-center justify-between gap-3 text-[15px]">
                {t.bookedBy}
                <select value={b.booked_by ?? ""} onChange={(e) => bookedBy(b, e.target.value)} className="min-h-11 rounded-xl border border-ink/20 bg-paper px-3">
                  <option value="">{t.unknown}</option>
                  {Object.entries(BOOKED_BY).map(([who, words]) => <option key={who} value={who}>{pick(words)}</option>)}
                </select>
              </label>
            </article>
          ))}
        {tab === "today" && toldNo.length > 0 && (
          <section data-testid="told-no" className="flex flex-col gap-3">
            <div>
              <h2 className="deva mt-2 text-[17px] font-semibold">{t.toldNo}</h2>
              <p className="deva text-[14px] text-fog">{t.toldNoNote}</p>
            </div>
            {toldNo.map((x) => (
              <div key={x.plot_id} className="deva rounded-xl border border-soil bg-night-2 p-3 text-[15px]">
                <div className="flex items-baseline justify-between gap-3">
                  <b className="text-[17px] font-semibold">{called(x.farmer)}</b>
                  <span className="text-right text-[14px] text-water-ink">{pick(OUTCOME[x.outcome ?? "no water yet"])}</span>
                </div>
                <div className="text-fog">
                  {x.kattha} {lang === "hi" ? "कट्ठा" : "kattha"} {cropName(x.crop, lang)}{x.at && ` · ${t.toldAt.replace("{at}", x.at)}`}
                </div>
                <div>{t.latest.replace("{day}", new Date(`${x.need_by}T12:00:00`).toLocaleDateString(lang === "hi" ? "hi-IN" : "en-GB", { weekday: "long", day: "numeric", month: "short" }))}</div>
              </div>
            ))}
          </section>
        )}

        {tab === "cash" && cashBook && (
          <section className="grid grid-cols-2 gap-3">
            {[
              [t.got, cashBook.paid_rs],
              [t.due, cashBook.due_rs],
              [t.share, cashBook.saur_mitra_share_rs],
            ].map(([k, v]) => (
              <div key={k as string} className="rounded-2xl border border-soil bg-night-2 p-4">
                <div className="deva text-[14px] opacity-70">{k}</div>
                <div className="num text-[30px] font-semibold">₹{Number(v).toLocaleString("en-IN")}</div>
              </div>
            ))}
          </section>
        )}

        {tab === "alerts" && (
          <section className="flex flex-col gap-3">
            {alerts.map((a) => (
              <div key={a.k} className={`deva rounded-2xl p-4 text-[16px] ${a.red ? "bg-fault text-white" : "border border-soil bg-night-2"}`}>{a.text}</div>
            ))}
            <Link href="/board" className="deva flex min-h-12 items-center justify-between rounded-2xl border border-soil bg-night-2 px-4 text-[16px] font-medium">{t.board} <span aria-hidden>→</span></Link>
            <h2 className="deva mt-2 text-[17px] font-semibold">{t.issues}</h2>
            {(issues ?? []).length === 0 && <p className="deva rounded-xl border border-dashed border-soil p-4 text-[15px] text-fog">{t.noIssues}</p>}
            {(issues ?? []).map((i) => (i.ask ? askCard(i) :
              <div key={i.id} className="deva rounded-xl border border-soil bg-night-2 p-3 text-[15px]">
                <b className="font-semibold">{pick(ISSUE[i.kind]) ?? i.kind}</b>{i.farmer && ` · ${called(i.farmer)}`}{i.note && <span className="block break-words text-fog">{i.note}</span>}
              </div>
            ))}
          </section>
        )}

        {tab === "soil" && (
          <section className="flex flex-col gap-3 rounded-2xl border border-soil bg-night-2 p-5">
            <label className="deva flex items-center justify-between gap-3 text-[15px]">
              {t.farmerPick}
              <select value={soilFarmer} onChange={(e) => setSoilFarmer(e.target.value)} className="min-h-11 flex-1 rounded-xl border border-ink/20 bg-paper px-3">
                {[...new Map((allBookings ?? []).filter((b) => b.pump_id === "P1").map((b) => [b.farmer_id, b.farmer])).entries(), ["H01", "Ramesh Sahni"]]
                  .filter((x, i, a) => a.findIndex((y) => y[0] === x[0]) === i)
                  .map(([id, name]) => <option key={id} value={id}>{called(name)}</option>)}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-3">
              <button onClick={() => readCard()} className="deva min-h-12 rounded-xl bg-ink text-[16px] font-semibold text-paper">{t.scan}</button>
              <label className="deva flex min-h-12 cursor-pointer items-center justify-center rounded-xl border border-ink/20 text-[16px]">
                {t.upload}
                <input type="file" accept="image/*" capture="environment" className="sr-only" onChange={(e) => e.target.files?.[0] && readCard(e.target.files[0])} />
              </label>
            </div>
            {cardLabel && <p className="text-[14px] opacity-70">{cardLabel}</p>}
            {card && (
              <div className="grid grid-cols-2 gap-2">
                {(["texture", "ph", "ec_dsm", "oc_pct", "n_kg_ha", "p_kg_ha", "k_kg_ha"] as const).map((k) => (
                  <label key={k} className="flex flex-col text-[14px] opacity-90">
                    <span className="deva">{pick(CARD[k])}</span>
                    <input value={card[k] ?? ""} inputMode={k === "texture" ? "text" : "decimal"}
                      onChange={(e) => setCard({ ...card, [k]: k === "texture" ? e.target.value : e.target.value === "" ? null : Number(e.target.value) })}
                      className="num min-h-10 rounded-lg border border-ink/20 bg-paper px-2 text-[15px]" />
                  </label>
                ))}
                <button onClick={applyCard} className="deva col-span-2 mt-1 min-h-12 rounded-xl bg-water-ink text-[16px] font-semibold text-white">{t.useCard}</button>
              </div>
            )}
            {soil && (
              <div role="status" className="rounded-xl bg-water/15 p-3">
                <p className="deva text-[16px]">{soil.texture_hi ?? soil.card.texture ?? "–"} · {t.water_every} <span className="num font-semibold">{soil.irrigate_when_depleted_mm} mm</span> <span className="num text-[14px] opacity-70">({t.was} {soil.default_irrigate_when_depleted_mm})</span></p>
                {soil.flags.map((f) => <p key={f.en} className="deva mt-1 text-[14px] text-sun-ink">{lang === "hi" ? f.hi : f.en}</p>)}
                <p className="deva mt-1 text-[14px] opacity-70">{lang === "hi" ? "खाद की सलाह: भारत-विस्तार 155261" : "Fertiliser advice: Bharat-VISTAAR 155261"}</p>
              </div>
            )}
          </section>
        )}

        {tab === "fix" && (
          <section className="rounded-2xl border border-soil bg-night-2 p-5">
            {!drive?.fault && !diag && <p className="deva text-[17px]">{t.nofault}</p>}
            {drive?.fault && !diag && (
              <>
                <p className="deva text-[18px] font-semibold text-fault">{t.fault} {drive.fault}: {faultName}</p>
                <button onClick={() => ask(0)} className="deva mt-4 min-h-12 w-full rounded-xl bg-ink text-[17px] font-semibold text-paper">{t.start}</button>
              </>
            )}
            {diag && (
              <div className="flex flex-col gap-3">
                <div className="num text-[14px] opacity-60">{(diag.step ?? 0) + 1} / {diag.of}</div>
                {diag.instruction_hi && <p className="deva text-[20px] leading-relaxed">{diag.instruction_hi}</p>}
                <p className={diag.instruction_hi ? "text-[14px] opacity-70" : "text-[18px]"}>{diag.instruction_en}</p>
                {!diag.done ? (
                  <button onClick={() => ask(step + 1)} className="deva min-h-12 rounded-xl bg-ink text-[17px] font-semibold text-paper">{t.next}</button>
                ) : (
                  <button
                    onClick={async () => {
                      await postJSON("/api/agents/copilot", { text: "haan", session_id: "mitra" });
                      setDiag(null);
                    }}
                    className="deva min-h-12 rounded-xl bg-leaf-ink text-[17px] font-semibold text-white"
                  >
                    {t.reset}
                  </button>
                )}
              </div>
            )}
          </section>
        )}
      </main>

      {confirm && (
        <Ask lang={lang} onClose={() => setConfirm(null)}
          title={<span className="deva">{lang === "hi" ? `${called(confirm.farmer)} से ₹${confirm.price_rs.toFixed(0)} नकद लिया?` : `Received ₹${confirm.price_rs.toFixed(0)} cash from ${confirm.farmer}?`}</span>}>
          {offer?.eligible && (
            <button onClick={() => payLater(confirm)} className="deva mt-4 min-h-12 w-full rounded-xl border-2 border-water-ink text-[16px] font-semibold text-water-ink">
              {t.harvest}: ₹{offer.pay_now_rs.toFixed(0)}, {offer.due ? `${offer.due.slice(8, 10)}/${offer.due.slice(5, 7)}: ` : ""}₹{(offer.after_harvest_rs + offer.fee_rs).toFixed(0)}
            </button>
          )}
          {offer && !offer.eligible && <p className="deva mt-3 text-[14px] text-fog">{lang === "hi" ? offer.reason_hi : offer.reason_en}</p>}
          <div className="mt-5 grid grid-cols-2 gap-3">
            <button onClick={() => setConfirm(null)} className="deva min-h-12 rounded-xl border border-ink/20 text-[16px]">{t.cancel}</button>
            <button onClick={() => collect(confirm)} className="deva min-h-12 rounded-xl bg-ink text-[16px] font-semibold text-paper">{t.confirm}</button>
          </div>
        </Ask>
      )}
      {askStart && (
        <Ask lang={lang} title={<span className="deva">{t.againAsk}</span>} onClose={() => setAskStart(false)}>
          <div className="mt-5 grid grid-cols-2 gap-3">
            <button onClick={() => setAskStart(false)} className="deva min-h-12 rounded-xl border border-ink/20 text-[16px]">{t.cancel}</button>
            <button onClick={() => machine("reset")} disabled={sending} className="deva min-h-12 rounded-xl bg-leaf-ink text-[16px] font-semibold text-white disabled:opacity-60">{t.againYes}</button>
          </div>
        </Ask>
      )}

      {/* The way to stop the machine is on every tab, in the same place. */}
      <div className="fixed inset-x-0 bottom-0 mx-auto max-w-md border-t border-ink/10 bg-paper md:absolute">
        {missed && <p role="alert" className="deva px-4 pt-3 text-[15px] font-semibold text-fault">{t.missed}</p>}
        <div className="px-4 py-2.5">
          {drive?.held ? (
            <button onClick={() => setAskStart(true)} className="deva min-h-14 w-full rounded-xl bg-ink text-[18px] font-semibold text-paper">{t.again}</button>
          ) : (
            <button onClick={() => machine("stop")} disabled={sending} className="deva min-h-14 w-full rounded-xl bg-fault text-[18px] font-semibold text-white disabled:opacity-60">{t.stop}</button>
          )}
        </div>
        <nav aria-label={lang === "hi" ? "ऑपरेटर ऐप" : "Operator app"} className="grid grid-cols-5 border-t border-ink/10">
        {([
          ["today", ICON.today, t.today],
          ["cash", ICON.cash, t.cash],
          ["alerts", ICON.alerts, t.alerts],
          ["fix", ICON.fix, t.fix],
          ["soil", ICON.soil, t.soil],
        ] as const).map(([k, icon, label]) => (
          <button key={k} onClick={() => setTab(k)} aria-current={tab === k ? "page" : undefined} className={`deva m-1 flex min-h-14 flex-col items-center justify-center gap-0.5 rounded-xl text-[14px] ${tab === k ? "bg-sun font-semibold text-ink" : "text-fog"}`}>
            <Icon d={icon} className="h-6 w-6" />
            {label}
            {k === "alerts" && alerts.some((a) => a.red) && <span className="sr-only">(needs attention)</span>}
          </button>
          ))}
        </nav>
      </div>
    </div>
    </div>
  );
}
