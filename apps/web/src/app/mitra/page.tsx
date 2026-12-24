"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Ask } from "@/components/Ask";
import { OPERATOR_TOKEN, postJSON, useApi } from "@/lib/api";

type Booking = { id: string; pump_id: string; farmer_id: string; farmer: string; tenant: boolean; crop: string | null; slot_start: string | null; slot_end: string | null; m3: number; m3_delivered: number; price_rs: number; status: string; paid: boolean; channel: string };
type Cash = { paid_rs: number; due_rs: number; bookings: number; saur_mitra_share_rs: number };
type Budget = { season: string; season_cap_m3: number; used_m3: number; used_fraction: number; alert: boolean };
type Drive = { state: string; fault: string | null; fault_name: string | null; freq_hz: number; power_kw: number; held?: boolean; stood_since?: string | null };
type Issue = { id: number; kind: string; note: string; status: string; at: string };
type Offer = { eligible: boolean; pay_now_rs: number; after_harvest_rs: number; fee_rs: number; due: string | null; reason_hi: string; reason_en: string };
type SoilRes = { taw_mm_per_m: number; taw_basis: string; texture_hi: string | null; irrigate_when_depleted_mm: number; default_irrigate_when_depleted_mm: number; interval_change: number; ratings: Record<string, string | null>; ph_class: string | null; flags: { en: string; hi: string }[]; card: Record<string, number | string | null> };
type Diag = { step?: number; of?: number; instruction_en: string; instruction_hi: string | null; done: boolean };

const T = {
  hi: { today: "आज", cash: "पैसा", alerts: "अलर्ट", fix: "मरम्मत", water: "पानी", collect: "नकद लिया", paid: "भुगतान हो गया", noSlot: "आज समय नहीं", confirm: "पक्का करें", cancel: "रहने दें", code: "कोड", due: "बाकी", got: "जमा", share: "आपका हिस्सा", offline: "इंटरनेट नहीं है: पिछला डेटा दिखा रहे हैं", nofault: "ड्राइव ठीक चल रहा है", start: "मरम्मत शुरू करें", next: "हो गया, आगे", reset: "ड्राइव रीसेट करें", budget: "भूजल बजट", fault: "फ़ॉल्ट", m3: "घन मीटर", rs: "₹", tenant: "बटाईदार", lang: "English", issues: "शिकायतें", harvest: "आधा अभी, बाकी फ़सल के बाद", later: "फ़सल के बाद", soil: "मिट्टी", scan: "नमूना कार्ड पढ़ें", upload: "कार्ड की फ़ोटो लें", farmerPick: "किसान", useCard: "खेत पर लागू करें", applied: "लागू हो गया", water_every: "पानी तब दें जब इतना सूखे", manual: "फ़ोटो नहीं पढ़ी जा सकी: मान हाथ से भरें", board: "पंप पर लगाने का बोर्ड छापें", stop: "मशीन रोकें", held: "मशीन रुकी है", heldSince: "{at} से रुकी है।", heldNote: "अपने आप नहीं चलेगी, अगले किसान के लिए भी नहीं। जिनका पानी बाकी है, उन्हें फ़ोन कर दिया है।", again: "फिर चालू करें", againAsk: "क्या सब लोग मशीन से दूर हैं और ढक्कन बंद है?", againYes: "हाँ, चालू करें", missed: "बात मशीन तक नहीं पहुँची। पंप का लाल बटन दबाएँ।" },
  en: { today: "Today", cash: "Cash", alerts: "Alerts", fix: "Repair", water: "water", collect: "Cash received", paid: "Paid", noSlot: "no slot today", confirm: "Confirm", cancel: "Cancel", code: "Code", due: "Due", got: "Collected", share: "Your share", offline: "Offline: showing the last saved data", nofault: "Drive is running normally", start: "Start the guided fix", next: "Done, next", reset: "Reset the drive", budget: "Groundwater budget", fault: "Fault", m3: "m³", rs: "₹", tenant: "tenant", lang: "हिंदी", issues: "Complaints", harvest: "Half now, rest after harvest", later: "after harvest", soil: "Soil", scan: "Read the sample card", upload: "Photograph a card", farmerPick: "Farmer", useCard: "Apply to the plot", applied: "Applied", water_every: "Water when the root zone has dried by", manual: "Photo could not be read: type the values", board: "Print the board for the pump house", stop: "Stop the machine", held: "The machine is stopped", heldSince: "Stopped since {at}.", heldNote: "It will not start by itself, not even for the next farmer. Whoever is waiting for water has been called.", again: "Start it again", againAsk: "Is everybody away from the machine and the cover closed?", againYes: "Yes, start it", missed: "The machine did not get this. Press the red button at the pump." },
};

const CROP_HI: Record<string, string> = { wheat: "गेहूँ", maize: "मक्का", paddy: "धान", potato: "आलू", veg_summer: "सब्ज़ी", fallow: "परती" };
const CHANNEL_HI: Record<string, string> = { ivr: "मिस्ड कॉल", whatsapp: "व्हाट्सऐप", mitra: "सौर मित्र", ussd: "यूएसएसडी", api: "ऐप" };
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
  const [tab, setTab] = useState<"today" | "cash" | "alerts" | "fix" | "soil">("today");
  const { data: allBookings, error, reload } = useApi<Booking[]>("/api/bookings", 4000);
  const bookings = useMemo(() => allBookings?.filter((b) => (b.pump_id ?? "P1") === "P1"), [allBookings]);
  const { data: budget } = useApi<Budget>("/api/budget", 8000);
  const { data: drive, reload: reloadDrive } = useApi<Drive>("/api/drive", 3000);
  const { data: snap } = useApi<{ clock: string }>("/api/state", 3000);
  const { data: issues } = useApi<Issue[]>("/api/issues", 8000);
  const [cashBook, setCashBook] = useState<Cash | null>(null);
  const [confirm, setConfirm] = useState<Booking | null>(null);
  const [codes, setCodes] = useState<Record<string, string>>({});
  const [diag, setDiag] = useState<Diag | null>(null);
  const [step, setStep] = useState(0);
  const [online, setOnline] = useState(true);
  const [offer, setOffer] = useState<Offer | null>(null);
  const [askStart, setAskStart] = useState(false);
  const [sending, setSending] = useState(false);
  const [missed, setMissed] = useState(false);
  const [laterNote, setLaterNote] = useState<Record<string, string>>({});
  const [soilFarmer, setSoilFarmer] = useState("H01");
  const [card, setCard] = useState<Record<string, number | string | null> | null>(null);
  const [cardLabel, setCardLabel] = useState<string | null>(null);
  const [soil, setSoil] = useState<SoilRes | null>(null);

  useEffect(() => {
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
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
    const r = await postJSON<{ card: Record<string, number | string | null> | null; label: string; needs_manual_entry?: boolean }>("/api/soil-card/read", body);
    setCardLabel(r.needs_manual_entry ? t.manual : r.label);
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
  const alerts = [
    ...(drive?.held ? [{ k: "held", text: `${t.held} (${drive.stood_since ?? ""})`, red: true }] : []),
    ...(drive?.fault ? [{ k: "fault", text: `${t.fault} ${drive.fault}: ${drive.fault_name}`, red: true }] : []),
    ...(budget ? [{ k: "budget", text: `${t.budget}: ${Math.round(budget.used_fraction * 100)}% (${Math.round(budget.used_m3)} / ${Math.round(budget.season_cap_m3)} ${t.m3})`, red: budget.alert }] : []),
  ];

  return (
    <div className="mitra min-h-dvh md:bg-paper-2 md:py-6" lang={lang}>
    <div className="relative mx-auto min-h-dvh max-w-md bg-paper pb-44 md:min-h-[860px] md:overflow-hidden md:rounded-[32px] md:shadow-2xl">
      <header className="sticky top-0 z-10 flex items-center justify-between border-b border-ink/10 bg-paper/95 px-4 py-3 backdrop-blur">
        <div>
          <h1 className="deva text-[20px] font-semibold leading-tight">{lang === "hi" ? "सौर मित्र" : "Saur Mitra"}</h1>
          <div className="text-[13px] text-fog">Pump P1 · Sunita Kumari</div>
        </div>
        <div className="flex items-center gap-2">
          <span className={`rounded-full px-2.5 py-1 text-[13px] font-medium ${drive?.fault || drive?.held ? "bg-fault text-white" : "bg-leaf-ink text-white"}`}>
            {drive?.held ? "STOP" : drive?.fault ? drive.fault : drive?.state === "operation_enabled" ? `${drive.freq_hz.toFixed(0)} Hz` : "RDY"}
          </span>
          <button onClick={() => setLang(lang === "hi" ? "en" : "hi")} className="rounded-full border border-ink/20 px-3 py-1.5 text-[13px]">
            {t.lang}
          </button>
        </div>
      </header>
      {(!online || error) && <div role="status" className="deva bg-sun px-4 py-2 text-[14px] text-ink">{t.offline}</div>}

      <main className="mx-auto flex max-w-xl flex-col gap-3 p-4">
        {tab === "today" && drive?.state === "operation_enabled" && (() => {
          const clock = snap?.clock ?? "";
          const now = (bookings ?? []).find((b) => b.slot_start && b.slot_end && b.slot_start <= clock && clock < b.slot_end);
          return (
            <section aria-live="polite" className="overflow-hidden rounded-2xl bg-water-ink p-4 text-white">
              <div className="deva text-[13px] opacity-80">{lang === "hi" ? "अभी चल रहा है" : "Running now"} · <span className="num">{clock}</span></div>
              <div className="deva mt-1 text-[20px] font-semibold">{now ? now.farmer : lang === "hi" ? "चक्की / बैटरी" : "Mill / batteries"}</div>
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
        {tab === "today" &&
          (bookings ?? []).map((b) => (
            <article key={b.id} className="rounded-2xl border border-soil bg-night-2 p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="deva text-[18px] font-semibold">{b.farmer}</div>
                  <div className="text-[13px] text-fog">
                    {lang === "hi" ? CROP_HI[b.crop ?? ""] ?? b.crop : b.crop} {b.tenant ? `· ${t.tenant}` : ""} · {lang === "hi" ? CHANNEL_HI[b.channel] ?? b.channel : b.channel}
                  </div>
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
                    {laterNote[b.id] && <span className="num ml-2 text-[13px] opacity-80">· {t.later} {laterNote[b.id]}</span>}
                  </div>
                ) : (
                  <button onClick={() => openConfirm(b)} className="deva min-h-12 w-full rounded-xl bg-ink text-[17px] font-semibold text-paper">
                    {t.collect} ₹{b.price_rs.toFixed(0)}
                  </button>
                )}
              </div>
            </article>
          ))}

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
            <h2 className="deva mt-2 text-[15px] font-semibold">{t.issues}</h2>
            {(issues ?? []).map((i) => (
              <div key={i.id} className="deva rounded-xl border border-soil bg-night-2 p-3 text-[14px]">
                <span className="num opacity-60">#{i.id} {i.at.slice(11, 16)}</span> {i.kind}: {i.note}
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
                  .map(([id, name]) => <option key={id} value={id}>{name}</option>)}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-3">
              <button onClick={() => readCard()} className="deva min-h-12 rounded-xl bg-ink text-[16px] font-semibold text-paper">{t.scan}</button>
              <label className="deva flex min-h-12 cursor-pointer items-center justify-center rounded-xl border border-ink/20 text-[16px]">
                {t.upload}
                <input type="file" accept="image/*" capture="environment" className="sr-only" onChange={(e) => e.target.files?.[0] && readCard(e.target.files[0])} />
              </label>
            </div>
            {cardLabel && <p className="text-[13px] opacity-70">{cardLabel}</p>}
            {card && (
              <div className="grid grid-cols-2 gap-2">
                {(["texture", "ph", "ec_dsm", "oc_pct", "n_kg_ha", "p_kg_ha", "k_kg_ha"] as const).map((k) => (
                  <label key={k} className="flex flex-col text-[13px] opacity-90">
                    <span className="num">{k}</span>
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
                <p className="deva text-[16px]">{soil.texture_hi ?? soil.card.texture ?? "–"} · {t.water_every} <span className="num font-semibold">{soil.irrigate_when_depleted_mm} mm</span> <span className="num text-[13px] opacity-70">(पहले {soil.default_irrigate_when_depleted_mm})</span></p>
                <p className="mt-1 text-[13px] opacity-70">{soil.taw_basis} · TAW {soil.taw_mm_per_m} mm/m · pH {soil.ph_class ?? "–"} · OC {soil.ratings.oc_pct ?? "–"} · N {soil.ratings.n_kg_ha ?? "–"}</p>
                {soil.flags.map((f) => <p key={f.en} className="deva mt-1 text-[14px] text-sun-ink">{lang === "hi" ? f.hi : f.en}</p>)}
                <p className="deva mt-1 text-[13px] opacity-70">{lang === "hi" ? "खाद की सलाह: भारत-विस्तार 155261" : "Fertiliser advice: Bharat-VISTAAR 155261"}</p>
              </div>
            )}
          </section>
        )}

        {tab === "fix" && (
          <section className="rounded-2xl border border-soil bg-night-2 p-5">
            {!drive?.fault && !diag && <p className="deva text-[17px]">{t.nofault}</p>}
            {drive?.fault && !diag && (
              <>
                <p className="deva text-[18px] font-semibold text-fault">{t.fault} {drive.fault}: {drive.fault_name}</p>
                <button onClick={() => ask(0)} className="deva mt-4 min-h-12 w-full rounded-xl bg-ink text-[17px] font-semibold text-paper">{t.start}</button>
              </>
            )}
            {diag && (
              <div className="flex flex-col gap-3">
                <div className="num text-[13px] opacity-60">{(diag.step ?? 0) + 1} / {diag.of}</div>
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
          title={<span className="deva">{lang === "hi" ? `${confirm.farmer} से ₹${confirm.price_rs.toFixed(0)} नकद लिया?` : `Received ₹${confirm.price_rs.toFixed(0)} cash from ${confirm.farmer}?`}</span>}>
          {offer?.eligible && (
            <button onClick={() => payLater(confirm)} className="deva mt-4 min-h-12 w-full rounded-xl border-2 border-water-ink text-[16px] font-semibold text-water-ink">
              {t.harvest}: ₹{offer.pay_now_rs.toFixed(0)} + ₹{(offer.after_harvest_rs + offer.fee_rs).toFixed(0)} {offer.due ? `${offer.due.slice(8, 10)}/${offer.due.slice(5, 7)}` : ""}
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
        <nav aria-label="Saur Mitra" className="grid grid-cols-5 border-t border-ink/10">
        {([
          ["today", ICON.today, t.today],
          ["cash", ICON.cash, t.cash],
          ["alerts", ICON.alerts, t.alerts],
          ["fix", ICON.fix, t.fix],
          ["soil", ICON.soil, t.soil],
        ] as const).map(([k, icon, label]) => (
          <button key={k} onClick={() => setTab(k)} aria-current={tab === k ? "page" : undefined} className={`deva flex min-h-16 flex-col items-center justify-center gap-0.5 text-[13px] ${tab === k ? "font-semibold text-ink" : "text-fog"}`}>
            <Icon d={icon} className="h-6 w-6" />
            {label}
            {k === "alerts" && alerts.some((a) => a.red) && <span className="sr-only">(needs attention)</span>}
          </button>
          ))}
        </nav>
      </div>
      <Link href="/twin" className="sr-only focus:not-sr-only">Dashboard</Link>
    </div>
    </div>
  );
}
