"use client";

import { useEffect, useState } from "react";
import { Border, Motif } from "@/components/Art";
import { getJSON, useCanon } from "@/lib/api";

export type Lang = "hi" | "en";
export const BOARD = {
  hi: {
    title: "सोलर पंप का पानी", sub: "सबके लिए, एक दाम पर", call: "पानी चाहिए? मिस्ड कॉल दें", number: "पंप का नंबर",
    per: "1 घन मीटर पानी, यानी 1,000 लीटर", kattha: "एक कट्ठा गेहूँ एक बार पूरा सींचने का दाम", perHa: "जहाँ {n} कट्ठे का एक हेक्टेयर होता है", about: "लगभग", less: "पानी कम, तो दाम भी कम: बादल में, या आलू की हल्की सिंचाई में",
    steps: [["parrot", "मिस्ड कॉल दें", "पैसे नहीं कटेंगे। फ़ोन आपको आएगा।"], ["sun", "समय और दाम सुनें", "पसंद हो तो हाँ कहें, नहीं तो ना।"], ["pot", "पैसा दें", "समय से आधा घंटा पहले तक, नक़द या फ़ोन से। आधा फ़सल के बाद भी दे सकते हैं।"], ["fish", "पानी और रसीद लें", "मीटर जितना गिने, उतना ही दाम।"]],
    rulesHead: "नियम", rules: ["खेत अपना हो या बटाई का, दाम और बारी एक। पंप मालिक का अपना खेत पहले।", "बारी फ़ोन से मिलती है, सिफ़ारिश से नहीं।", "बादल आए या मशीन रुके, तो हम फ़ोन करेंगे।", "पानी पूरा न मिले, तो बाकी अगली सुबह सबसे पहले।", "ज़मीन के नीचे का पानी सबका है। सीमा पूरी हो जाए, तो पंप नहीं चलेगा।"],
    safeHead: "ख़तरा दिखे, तो लाल बटन दबाएँ", safe: ["चक्की के पट्टे से हाथ, दुपट्टा और बच्चे दूर रखें।", "डिब्बा सिर्फ़ मिस्त्री खोले। बंद होने पर भी अंदर करंट रह सकता है।"],
    keeper: "पंप की देखभाल", complain: "शिकायत",
  },
  en: {
    title: "Water from the solar pump", sub: "For everybody, at one price", call: "Need water? Give a missed call", number: "The pump's number",
    per: "1 cubic metre of water, which is 1,000 litres", kattha: "to water one kattha of wheat once", perHa: "where {n} kattha make a hectare", about: "about", less: "Less water, less to pay: under cloud, or for a light watering of potatoes",
    steps: [["parrot", "Give a missed call", "It costs nothing. We call you back."], ["sun", "Hear the time and the price", "Say yes if you like it, no if you do not."], ["pot", "Pay", "Up to half an hour before your time, in cash or by phone. Half can wait until after the harvest."], ["fish", "Take the water and the receipt", "You pay for what the meter counts."]],
    rulesHead: "Rules", rules: ["Own land or shared land: one price, one queue. The pump owner's own field comes first.", "Turns are given by phone, not by favour.", "If a cloud comes or the machine stops, we call you.", "If the water is not complete, the rest comes first next morning.", "The water under the ground is everybody's. When the limit is reached the pump stays off."],
    safeHead: "Danger? Press the red button", safe: ["Keep hands, scarves and children away from the belt of the mill.", "Only the electrician opens the box. There can be current inside even when it is off."],
    keeper: "In charge of the pump", complain: "Complaints",
  },
} satisfies Record<Lang, unknown>;

/** On every sheet, in Hindi first: whoever reads only one of the two has to understand it. */
const NOT_FOR_DRINKING = ["यह पानी पीने के लिए नहीं है।", "This water is not for drinking."] as const;

type Constants = Record<string, { value: number } | undefined>;
/** What water costs: for one cubic metre, and for one kattha watered once, both from the project's own constants.
 *  A kattha is not the same size everywhere, so the sheet says how many make a hectare, and the operator can put in the local number. */
function usePrices(katthaHere?: number) {
  const price = useCanon()?.numbers.price_solar.value;
  const [c, setC] = useState<Constants | null>(null);
  useEffect(() => { getJSON<Constants>("/api/constants").then(setC).catch(() => {}); }, []);
  const m3 = typeof price === "number" ? price : null;
  const mm = c?.buyer_depth_mm?.value, perHa = katthaHere ?? c?.katha_per_ha?.value;
  return { perHa: perHa ? String(perHa) : "…", m3: m3 === null ? "…" : m3.toFixed(2), kattha: m3 !== null && mm && perHa ? String(Math.round((m3 * mm * 10) / perHa)) : "…" }; // 1 mm on a hectare is 10 m³
}

/** The sheet itself. It lays itself out by its own width, so it can hang on a wall in a page or fill an A4. */
export function BoardSheet({ lang, who, short = false, className = "" }: { lang: Lang; who?: { number: string; keeper: string; complain: string; perHa?: number }; short?: boolean; className?: string }) {
  const t = BOARD[lang];
  const { m3, kattha, perHa } = usePrices(who?.perHa);
  const pad = "px-5 @xl:px-10";
  const Title = short ? "p" : "h1", Head = short ? "p" : "h2";
  return (
    <div lang={lang} className={`deva @container bg-paper text-ink ${className}`}>
      <header className={`flex items-center justify-between gap-4 bg-sun ${short ? "py-3.5" : "py-5"} ${pad}`}>
        <div>
          <Title className={`font-display leading-tight ${short ? "text-[30px] @md:text-[36px]" : "text-[32px] @xl:text-[50px]"}`}>{t.title}</Title>
          <p className="text-[18px] font-semibold @xl:text-[24px]">{t.sub}</p>
        </div>
        <span className={short ? "hidden shrink-0 @xs:block" : "shrink-0"}><Motif name="sun" size={short ? 76 : 104} /></span>
      </header>
      <Border id={short ? "board-short" : "board"} />

      <section className="grid border-b-4 border-ink @md:grid-cols-[1fr_1.1fr]">
        <div className={`bg-water-ink py-5 text-white ${pad}`}>
          <Head className="text-balance text-[22px] font-bold leading-snug @xl:text-[28px]">{t.call}</Head>
          <p className="mt-2 text-[15px]">{t.number}</p>
          <p className="num mt-1 min-h-[52px] border-b-2 border-dashed border-white/80 text-[34px] font-bold tracking-wide @xl:text-[38px]">{who?.number}</p>
        </div>
        <div className={`py-5 ${pad}`}>
          <p className="flex items-baseline gap-3"><span className="num text-[50px] font-bold leading-none @xl:text-[58px]">₹{m3}</span></p>
          <p className="mt-1.5 text-[17px] font-semibold leading-snug">{t.per}</p>
          <p className="mt-3 border-t-2 border-ink/15 pt-2.5 text-[17px] leading-snug"><span className="mr-2">{t.about}</span><b className="num text-[30px] font-bold leading-none">₹{kattha}</b><span className="block font-semibold">{t.kattha}</span><span className="block text-[15px]" data-testid="per-ha">{t.perHa.replace("{n}", perHa)}</span></p>
          <p className="mt-1.5 text-[15px] leading-snug">{t.less}</p>
        </div>
      </section>

      <p className={`flex items-center gap-3 border-b-4 border-ink bg-[#d9ecf5] font-bold leading-snug ${short ? "py-2 text-[17px]" : "py-3 text-[20px] @xl:text-[24px]"} ${pad}`} data-testid="not-for-drinking">
        <svg viewBox="0 0 32 32" className="h-9 w-9 shrink-0" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M9 6h14l-2 20H11zM10 13h12" /><circle cx="16" cy="16" r="14" stroke="var(--fault)" /><path d="M6 6l20 20" stroke="var(--fault)" /></svg>
        <span><span lang="hi">{NOT_FOR_DRINKING[0]}</span> <span lang="en" className="font-semibold">{NOT_FOR_DRINKING[1]}</span></span>
      </p>

      <ol className={`grid gap-x-8 gap-y-4 @md:grid-cols-2 ${short ? "py-5" : "py-6"} ${pad}`}>
        {t.steps.map(([motif, head, text], i) => (
          <li key={head} className="flex items-center gap-3.5">
            <Motif name={motif} size={short ? 52 : 64} />
            <span><b className={`block font-bold leading-snug ${short ? "text-[18px]" : "text-[21px]"}`}>{i + 1}. {head}</b><span className={`block text-pretty leading-snug ${short ? "text-[15px]" : "text-[17px]"}`}>{text}</span></span>
          </li>
        ))}
      </ol>

      {!short && (
        <section className={`border-t-2 border-ink/20 py-6 ${pad}`}>
          <h2 className="text-[24px] font-bold">{t.rulesHead}</h2>
          <ul className="mt-2 flex list-disc flex-col gap-1.5 pl-6 text-[18px] leading-snug">{t.rules.map((r) => <li key={r}>{r}</li>)}</ul>
        </section>
      )}

      <section className={`bg-fault text-white ${short ? "py-3" : "py-6"} ${pad}`}>
        <Head className={`font-bold ${short ? "text-[20px]" : "text-[26px]"}`}>{t.safeHead}</Head>
        {!short && <ul className="mt-2 flex list-disc flex-col gap-1.5 pl-6 text-[18px] leading-snug">{t.safe.map((r) => <li key={r}>{r}</li>)}</ul>}
      </section>

      {!short && (
        <footer className={`grid gap-4 py-6 text-[17px] @md:grid-cols-2 ${pad}`}>
          {([[t.keeper, who?.keeper], [t.complain, who?.complain]] as const).map(([label, v]) => (
            <p key={label}>{label}<span className="mt-1 block min-h-9 break-words border-b-2 border-dashed border-ink/60 text-[22px] font-semibold">{v}</span></p>
          ))}
        </footer>
      )}
    </div>
  );
}
