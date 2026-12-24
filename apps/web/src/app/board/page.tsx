"use client";

import Link from "next/link";
import { useState } from "react";
import { Border, Motif } from "@/components/Art";
import { useCanon } from "@/lib/api";

type Lang = "hi" | "en";
const T = {
  hi: {
    title: "सोलर पंप का पानी", sub: "सबके लिए, एक दाम पर", call: "पानी चाहिए? मिस्ड कॉल दें", number: "पंप का नंबर",
    per: "1 घन मीटर पानी, यानी 1,000 लीटर", hour: (rs: string) => `पूरी धूप में एक घंटे का लगभग ₹${rs}`, less: "बादल में पानी कम, तो दाम भी कम",
    steps: [["parrot", "मिस्ड कॉल दें", "पैसे नहीं कटेंगे। फ़ोन आपको आएगा।"], ["sun", "समय और दाम सुनें", "पसंद हो तो हाँ कहें, नहीं तो ना।"], ["pot", "पैसा दें", "समय से आधा घंटा पहले तक, नक़द या फ़ोन से।"], ["fish", "पानी और रसीद लें", "मीटर जितना गिने, उतना ही दाम।"]],
    rulesHead: "नियम", rules: ["खेत अपना हो या बटाई का, दाम और बारी एक। पंप मालिक का अपना खेत पहले।", "बारी फ़ोन से मिलती है, सिफ़ारिश से नहीं।", "बादल आए या मशीन रुके, तो हम फ़ोन करेंगे।", "पानी पूरा न मिले, तो बाकी अगली सुबह सबसे पहले।", "ज़मीन के नीचे का पानी सबका है। सीमा पूरी हो जाए, तो पंप नहीं चलेगा।"],
    safeHead: "ख़तरा दिखे, तो लाल बटन दबाएँ", safe: ["चक्की के पट्टे से हाथ, दुपट्टा और बच्चे दूर रखें।", "डिब्बा सिर्फ़ मिस्त्री खोले। बंद होने पर भी अंदर करंट रह सकता है।"],
    keeper: "पंप की देखभाल", complain: "शिकायत",
  },
  en: {
    title: "Water from the solar pump", sub: "For everybody, at one price", call: "Need water? Give a missed call", number: "The pump's number",
    per: "1 cubic metre of water, which is 1,000 litres", hour: (rs: string) => `about ₹${rs} for an hour in full sun`, less: "less water under cloud, so less to pay",
    steps: [["parrot", "Give a missed call", "It costs nothing. We call you back."], ["sun", "Hear the time and the price", "Say yes if you like it, no if you do not."], ["pot", "Pay", "Up to half an hour before your time, in cash or by phone."], ["fish", "Take the water and the receipt", "You pay for what the meter counts."]],
    rulesHead: "Rules", rules: ["Own land or shared land: one price, one queue. The pump owner's own field comes first.", "Turns are given by phone, not by favour.", "If a cloud comes or the machine stops, we call you.", "If the water is not complete, the rest comes first next morning.", "The water under the ground is everybody's. When the limit is reached the pump stays off."],
    safeHead: "Danger? Press the red button", safe: ["Keep hands, scarves and children away from the belt of the mill.", "Only the electrician opens the box. There can be current inside even when it is off."],
    keeper: "In charge of the pump", complain: "Complaints",
  },
} satisfies Record<Lang, unknown>;

/** The board that hangs at the pump. The operator fills in the numbers and prints it on one A4 or A3 sheet. */
export default function BoardPage() {
  const [lang, setLang] = useState<Lang>("hi");
  const [who, setWho] = useState({ number: "", keeper: "", complain: "" });
  const t = T[lang];
  const price = useCanon()?.numbers.price_solar;
  const rs = typeof price?.value === "number" ? price.value.toFixed(2) : "4.00";
  const hour = /₹(\d+) for an hour/.exec(price?.text ?? "")?.[1] ?? "120";
  const field = (k: keyof typeof who, label: string) => (
    <label className="flex min-w-0 flex-1 flex-col text-[14px] text-fog">
      {label}
      <input value={who[k]} onChange={(e) => setWho({ ...who, [k]: e.target.value.slice(0, 40) })} className="mt-1 min-h-11 w-full min-w-0 rounded-xl border border-soil bg-paper px-3 text-[16px] text-ink" />
    </label>
  );
  return (
    <div className="min-h-dvh bg-night-3 pb-10 print:bg-white print:pb-0">
      <div className="mx-auto max-w-[820px] px-4 py-5 print:hidden">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link href="/mitra" className="inline-flex min-h-11 items-center text-[15px] underline underline-offset-4">Back to the operator app</Link>
          <span className="flex gap-2">
            <button onClick={() => setLang(lang === "hi" ? "en" : "hi")} className="min-h-11 rounded-full border border-ink/25 px-4 text-[15px]">{lang === "hi" ? "Read it in English" : "हिन्दी में देखें"}</button>
            <button onClick={() => window.print()} className="min-h-11 rounded-full bg-ink px-5 text-[15px] font-semibold text-paper">Print</button>
          </span>
        </div>
        <div className="mt-4 flex flex-col gap-3 sm:flex-row">
          {field("number", "Number for missed calls")}
          {field("keeper", "Name of the operator")}
          {field("complain", "Number for complaints")}
        </div>
      </div>

      <main lang={lang} className="board deva mx-auto max-w-[820px] bg-paper text-ink shadow-lg print:max-w-none print:shadow-none">
        <header className="flex items-center justify-between gap-4 bg-sun px-6 py-6 sm:px-10">
          <div>
            <h1 className="font-display text-[34px] leading-tight sm:text-[50px]">{t.title}</h1>
            <p className="text-[19px] font-semibold sm:text-[24px]">{t.sub}</p>
          </div>
          <Motif name="sun" size={104} />
        </header>
        <Border id="board" />

        <section className="grid border-b-4 border-ink sm:grid-cols-[1.15fr_1fr]">
          <div className="bg-water-ink px-6 py-6 text-white sm:px-10">
            <h2 className="text-[24px] font-bold leading-snug sm:text-[28px]">{t.call}</h2>
            <p className="mt-2 text-[15px]">{t.number}</p>
            <p className="num mt-1 min-h-[52px] border-b-2 border-dashed border-white/80 text-[34px] font-bold tracking-wide sm:text-[38px]">{who.number}</p>
          </div>
          <div className="px-6 py-6 sm:px-10">
            <p className="num text-[58px] font-bold leading-none">₹{rs}</p>
            <p className="mt-2 text-[18px] font-semibold leading-snug">{t.per}</p>
            <p className="mt-1 text-[16px] leading-snug">{t.hour(hour)}; {t.less}</p>
          </div>
        </section>

        <ol className="grid gap-x-8 gap-y-5 px-6 py-7 sm:grid-cols-2 sm:px-10">
          {t.steps.map(([motif, head, text], i) => (
            <li key={head} className="flex items-center gap-4">
              <Motif name={motif} size={64} />
              <span><b className="block text-[21px] font-bold leading-snug">{i + 1}. {head}</b><span className="block text-[17px] leading-snug">{text}</span></span>
            </li>
          ))}
        </ol>

        <section className="border-t-2 border-ink/20 px-6 py-6 sm:px-10">
          <h2 className="text-[24px] font-bold">{t.rulesHead}</h2>
          <ul className="mt-2 flex list-disc flex-col gap-1.5 pl-6 text-[18px] leading-snug">{t.rules.map((r) => <li key={r}>{r}</li>)}</ul>
        </section>

        <section className="bg-fault px-6 py-6 text-white sm:px-10">
          <h2 className="text-[26px] font-bold">{t.safeHead}</h2>
          <ul className="mt-2 flex list-disc flex-col gap-1.5 pl-6 text-[18px] leading-snug">{t.safe.map((r) => <li key={r}>{r}</li>)}</ul>
        </section>

        <footer className="grid gap-4 px-6 py-6 text-[17px] sm:grid-cols-2 sm:px-10">
          {([[t.keeper, who.keeper], [t.complain, who.complain]] as const).map(([label, v]) => (
            <p key={label}>{label}<span className="mt-1 block min-h-9 border-b-2 border-dashed border-ink/60 text-[22px] font-semibold">{v}</span></p>
          ))}
        </footer>
      </main>
      <style>{`@media print { @page { size: A4 portrait; margin: 0 } html, body { background: #fff } .board { zoom: 0.98; min-height: 100vh; -webkit-print-color-adjust: exact; print-color-adjust: exact } }`}</style>
    </div>
  );
}
