import type { Lang } from "@/lib/crops";

/** The call screen in the language of the call. Draft wording, like the rest (docs/decisions/0005-languages.md). */
const en = {
  saathi: "SinchaiSlot Saathi", pump: "The pump in your village", dialing: "Calling…", missed: "Missed call given", free: "It cost you nothing. Your phone will ring now.",
  incoming: "Incoming call", over: "Call ended", accept: "Answer", decline: "Decline", hangUp: "Hang up", speaking: "Saathi is speaking…", speak: "Speak now",
  done: "tap when done", thinking: "One moment…", keys: "Press 1 or 2", keypad: "Keypad", pressed: "Pressed", notHeard: "I did not hear you. Please say it again, or press a key.",
  noMic: "The microphone is not available here. Answer with the keys.", failed: "The call did not go through. Please try again.",
};
type Words = typeof en;
const hi: Words = {
  saathi: "सिंचाईस्लॉट साथी", pump: "आपके गाँव का पंप", dialing: "फ़ोन लग रहा है…", missed: "मिस्ड कॉल हो गई", free: "आपका कुछ नहीं लगा। अब आपके फ़ोन की घंटी बजेगी।",
  incoming: "फ़ोन आ रहा है", over: "बात पूरी हुई", accept: "उठाएँ", decline: "काटें", hangUp: "फ़ोन रखें", speaking: "साथी बोल रहा है…", speak: "अब बोलिए",
  done: "बोलकर दबाएँ", thinking: "एक मिनट…", keys: "1 या 2 दबाएँ", keypad: "बटन", pressed: "दबाया", notHeard: "आवाज़ नहीं आई। फिर से बोलिए, या बटन दबाइए।",
  noMic: "यहाँ माइक नहीं चल रहा। बटन दबाकर जवाब दें।", failed: "फ़ोन नहीं लगा। फिर कोशिश करें।",
};
const mai: Words = {
  saathi: "सिंचाईस्लॉट साथी", pump: "अहाँक गामक पंप", dialing: "फोन लागि रहल अछि…", missed: "मिस्ड कॉल भऽ गेल", free: "अहाँक किछु नहि लागल। आब अहाँक फोनक घंटी बाजत।",
  incoming: "फोन आबि रहल अछि", over: "गप पूरा भेल", accept: "उठाउ", decline: "काटू", hangUp: "फोन राखू", speaking: "साथी बाजि रहल अछि…", speak: "आब बाजू",
  done: "बाजि कऽ दबाउ", thinking: "एक मिनट…", keys: "1 वा 2 दबाउ", keypad: "बटन", pressed: "दबाओल", notHeard: "आवाज नहि आएल। फेर बाजू, वा बटन दबाउ।",
  noMic: "एतय माइक नहि चलि रहल अछि। बटन दबा कऽ जवाब दिअ।", failed: "फोन नहि लागल। फेर कोशिश करू।",
};
const bho: Words = {
  saathi: "सिंचाईस्लॉट साथी", pump: "राउर गाँव के पंप", dialing: "फोन लागत बा…", missed: "मिस्ड कॉल हो गइल", free: "राउर कुछ ना लागल। अब राउर फोन के घंटी बाजी।",
  incoming: "फोन आवत बा", over: "बात पूरा भइल", accept: "उठाईं", decline: "काटीं", hangUp: "फोन रखीं", speaking: "साथी बोलत बा…", speak: "अब बोलीं",
  done: "बोल के दबाईं", thinking: "एक मिनट…", keys: "1 भा 2 दबाईं", keypad: "बटन", pressed: "दबवनी", notHeard: "आवाज ना आइल। फेर बोलीं, भा बटन दबाईं।",
  noMic: "एहिजा माइक नइखे चलत। बटन दबा के जवाब दीं।", failed: "फोन ना लागल। फेर कोसिस करीं।",
};
export const CALL: Record<Lang, Words> = { en, hi, mai, bho };
