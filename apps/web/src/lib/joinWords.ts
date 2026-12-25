import type { Lang } from "@/lib/crops";

/** The page on a visitor's own phone, in the language they chose for the call. */
const en = {
  youAre: "For the next few minutes you are", rent: "You rent {k} kattha of {crop}.", own: "You farm {k} kattha of {crop}.", need: "The field needs {m3} m³ of water, and you own no pump.",
  language: "Language of this page and of the call", finding: "Finding you a field…",
  missed: "Missed call", ringing: "Ringing…", missedHead: "Give the pump a missed call", missedNote: "It costs the farmer nothing. The pump calls back.",
  back: "The pump calls back", backNote: "Nothing is booked until you press 1.", yes: "1 · Yes", no: "2 · No", part: "3 · The part that fits", nobody: "0 · Nobody", again: "Call again",
  booked: "Booked: {from} to {to}", tomorrow: "Booked: first sun tomorrow", pay: "Pay ₹{rs}", payNote: "Test payment. No money moves.",
  paid: "Paid. Your water runs {from} to {to}", paidTomorrow: "Paid. Your water runs at first sun tomorrow", running: "Your water is running", done: "Your field is watered",
  next: "Now the cloud has to come. Press “Go to the cloud” on the big screen, or here:", cloud: "Go to the cloud", playing: "Playing the day…", keep: "Keep this page open: this phone will ring.",
  calls: "Saathi is calling", called: "Saathi called you", hear: "Hear it", earlier: "Before that", unlock: "Unlock code", unlockNote: "Works once, on this pump, even with no network.",
  given: "Water delivered", of: "of {m3} m³", receipt: "Receipt {id}: {m3} m³, {kwh} kWh of sun, {from} to {to}", newDay: "The day has started again on the big screen. You can book once more.",
  full: "The village is full today.", fullNote: "Every farmer who needs water has a player already. Ask for Reset on the main screen, then try again.",
  away: "The village is not answering.", awayNote: "The server cannot be reached from this phone just now. Check the network and try again.", retry: "Try again", trouble: "The village did not answer. Please try again in a moment.",
  foot: "A made-up village on the real weather of {day}. The names are invented.", tour: "Back to the tour", time: "Village time",
};
export type Words = typeof en;
const hi: Words = {
  youAre: "अगले कुछ मिनट के लिए आप हैं", rent: "आप बटाई पर {k} कट्ठा {crop} करते हैं।", own: "आपका {k} कट्ठा {crop} है।", need: "खेत को {m3} घन मीटर पानी चाहिए, और आपके पास पंप नहीं है।",
  language: "इस पेज और फ़ोन की भाषा", finding: "आपके लिए खेत ढूँढ रहे हैं…",
  missed: "मिस्ड कॉल", ringing: "घंटी जा रही है…", missedHead: "पंप को मिस्ड कॉल दें", missedNote: "किसान का कुछ नहीं लगता। पंप ख़ुद फ़ोन करता है।",
  back: "पंप का फ़ोन आया", backNote: "जब तक आप 1 नहीं दबाते, कुछ बुक नहीं होता।", yes: "1 · हाँ", no: "2 · नहीं", part: "3 · जितना हो सके", nobody: "0 · किसी से नहीं", again: "फिर फ़ोन करें",
  booked: "बुक हो गया: {from} से {to}", tomorrow: "बुक हो गया: कल सुबह की पहली धूप में", pay: "₹{rs} दें", payNote: "यह जाँच का भुगतान है। असली पैसा नहीं जाता।",
  paid: "पैसा मिल गया। आपका पानी {from} से {to}", paidTomorrow: "पैसा मिल गया। आपका पानी कल सुबह की पहली धूप में", running: "आपका पानी चल रहा है", done: "आपका खेत भर गया",
  next: "अब बादल आना बाकी है। बड़ी स्क्रीन पर “Go to the cloud” दबाएँ, या यहाँ:", cloud: "बादल लाएँ", playing: "दिन चल रहा है…", keep: "यह पेज खुला रखें: इसी फ़ोन की घंटी बजेगी।",
  calls: "साथी का फ़ोन आ रहा है", called: "साथी ने फ़ोन किया", hear: "सुनें", earlier: "इससे पहले", unlock: "पंप का कोड", unlockNote: "एक बार चलता है, इसी पंप पर, बिना नेटवर्क के भी।",
  given: "मिला हुआ पानी", of: "{m3} घन मीटर में से", receipt: "रसीद {id}: {m3} घन मीटर, {kwh} यूनिट धूप की बिजली, {from} से {to}", newDay: "बड़ी स्क्रीन पर दिन फिर से शुरू हुआ है। आप फिर बुक कर सकते हैं।",
  full: "आज गाँव भरा हुआ है।", fullNote: "जिन किसानों को पानी चाहिए, उन सबको कोई न कोई खेल रहा है। बड़ी स्क्रीन पर Reset दबवाएँ, फिर कोशिश करें।",
  away: "गाँव से जवाब नहीं आ रहा।", awayNote: "इस फ़ोन से सर्वर तक बात नहीं पहुँच रही। नेटवर्क देखें और फिर कोशिश करें।", retry: "फिर कोशिश करें", trouble: "गाँव से जवाब नहीं आया। थोड़ी देर में फिर कोशिश करें।",
  foot: "बनाया हुआ गाँव, {day} का असली मौसम। नाम भी बनाए हुए हैं।", tour: "टूर पर वापस", time: "गाँव का समय",
};
const mai: Words = {
  youAre: "अगिला किछु मिनट लेल अहाँ छी", rent: "अहाँ बटाइ पर {k} कट्ठा {crop} करैत छी।", own: "अहाँक {k} कट्ठा {crop} अछि।", need: "खेत केँ {m3} घन मीटर पानि चाही, आ अहाँ लग पंप नहि अछि।",
  language: "एहि पेज आ फोनक भाषा", finding: "अहाँ लेल खेत ताकि रहल छी…",
  missed: "मिस्ड कॉल", ringing: "घंटी जा रहल अछि…", missedHead: "पंप केँ मिस्ड कॉल दिअ", missedNote: "किसानक किछु नहि लगैत अछि। पंप अपने फोन करैत अछि।",
  back: "पंपक फोन आएल", backNote: "जाबत अहाँ 1 नहि दबाएब, किछु बुक नहि होएत।", yes: "1 · हँ", no: "2 · नै", part: "3 · जतेक भऽ सकय", nobody: "0 · ककरो सँ नहि", again: "फेर फोन करू",
  booked: "बुक भऽ गेल: {from} सँ {to}", tomorrow: "बुक भऽ गेल: काल्हि भोरक पहिल रौद मे", pay: "₹{rs} दिअ", payNote: "ई जाँचक भुगतान अछि। असली पाइ नहि जाइत अछि।",
  paid: "पाइ भेटि गेल। अहाँक पानि {from} सँ {to}", paidTomorrow: "पाइ भेटि गेल। अहाँक पानि काल्हि भोरक पहिल रौद मे", running: "अहाँक पानि चलि रहल अछि", done: "अहाँक खेत भरि गेल",
  next: "आब बादल आएब बाँकी अछि। बड़का स्क्रीन पर “Go to the cloud” दबाउ, वा एतय:", cloud: "बादल आनू", playing: "दिन चलि रहल अछि…", keep: "ई पेज खुजल राखू: एही फोनक घंटी बाजत।",
  calls: "साथीक फोन आबि रहल अछि", called: "साथी फोन केलक", hear: "सुनू", earlier: "एहि सँ पहिने", unlock: "पंपक कोड", unlockNote: "एक बेर चलैत अछि, एही पंप पर, बिनु नेटवर्कक सेहो।",
  given: "भेटल पानि", of: "{m3} घन मीटर मे सँ", receipt: "रसीद {id}: {m3} घन मीटर, {kwh} यूनिट रौदक बिजली, {from} सँ {to}", newDay: "बड़का स्क्रीन पर दिन फेर सँ शुरू भेल अछि। अहाँ फेर बुक कऽ सकैत छी।",
  full: "आइ गाम भरल अछि।", fullNote: "जाहि किसान केँ पानि चाही, सभ केँ क्यो ने क्यो खेला रहल अछि। बड़का स्क्रीन पर Reset दबबाउ, फेर कोशिश करू।",
  away: "गाम सँ जवाब नहि आबि रहल अछि।", awayNote: "एहि फोन सँ सर्वर धरि बात नहि पहुँचि रहल अछि। नेटवर्क देखू आ फेर कोशिश करू।", retry: "फेर कोशिश करू", trouble: "गाम सँ जवाब नहि आएल। कनी काल मे फेर कोशिश करू।",
  foot: "बनाओल गाम, {day} केर असली मौसम। नाम सेहो बनाओल अछि।", tour: "टूर पर घुरू", time: "गामक समय",
};
const bho: Words = {
  youAre: "अगिला कुछ मिनट खातिर रउआ बानी", rent: "रउआ बटाई पर {k} कट्ठा {crop} करेनी।", own: "राउर {k} कट्ठा {crop} बा।", need: "खेत के {m3} घन मीटर पानी चाहीं, आ रउआ लगे पंप नइखे।",
  language: "एह पेज आ फोन के भाषा", finding: "रउआ खातिर खेत खोजत बानी…",
  missed: "मिस्ड कॉल", ringing: "घंटी जात बा…", missedHead: "पंप के मिस्ड कॉल दीं", missedNote: "किसान के कुछ ना लागे। पंप अपने फोन करेला।",
  back: "पंप के फोन आइल", backNote: "जब ले रउआ 1 ना दबाइब, कुछ बुक ना होई।", yes: "1 · हँ", no: "2 · ना", part: "3 · जेतना हो सके", nobody: "0 · केहू से ना", again: "फेर फोन करीं",
  booked: "बुक हो गइल: {from} से {to}", tomorrow: "बुक हो गइल: काल्ह सबेरे के पहिला घाम में", pay: "₹{rs} दीं", payNote: "ई जाँच के भुगतान ह। असली पइसा ना जाला।",
  paid: "पइसा मिल गइल। राउर पानी {from} से {to}", paidTomorrow: "पइसा मिल गइल। राउर पानी काल्ह सबेरे के पहिला घाम में", running: "राउर पानी चलत बा", done: "राउर खेत भर गइल",
  next: "अब बादर आवे के बाकी बा। बड़का स्क्रीन पर “Go to the cloud” दबाईं, भा एहिजा:", cloud: "बादर ले आईं", playing: "दिन चलत बा…", keep: "ई पेज खुलल राखीं: एही फोन के घंटी बाजी।",
  calls: "साथी के फोन आवत बा", called: "साथी फोन कइलस", hear: "सुनीं", earlier: "एकरा से पहिले", unlock: "पंप के कोड", unlockNote: "एक बेर चलेला, एही पंप पर, बिना नेटवर्क के भी।",
  given: "मिलल पानी", of: "{m3} घन मीटर में से", receipt: "रसीद {id}: {m3} घन मीटर, {kwh} यूनिट घाम के बिजली, {from} से {to}", newDay: "बड़का स्क्रीन पर दिन फेर से शुरू भइल बा। रउआ फेर बुक कर सकेनी।",
  full: "आज गाँव भरल बा।", fullNote: "जवना किसान के पानी चाहीं, सबके केहू ना केहू खेलत बा। बड़का स्क्रीन पर Reset दबवाईं, फेर कोसिस करीं।",
  away: "गाँव से जवाब नइखे आवत।", awayNote: "एह फोन से सर्वर ले बात नइखे पहुँचत। नेटवर्क देखीं आ फेर कोसिस करीं।", retry: "फेर कोसिस करीं", trouble: "गाँव से जवाब ना आइल। तनी देर में फेर कोसिस करीं।",
  foot: "बनावल गाँव, {day} के असली मौसम। नाम भी बनावल बा।", tour: "टूर पर वापस", time: "गाँव के समय",
};
export const JOIN: Record<Lang, Words> = { en, hi, mai, bho };
export const put = (s: string, v: Record<string, string | number>) => s.replace(/\{(\w+)\}/g, (_, k: string) => String(v[k] ?? ""));
