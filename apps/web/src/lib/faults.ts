// What a fault code of the drive means, in words: English, then Hindi. The codes are Schneider's.
const WORDS: Record<string, [string, string]> = {
  OHF: ["The drive got too hot", "ड्राइव बहुत गर्म हो गई"], OLF: ["Too much load on the motor", "मोटर पर ज़्यादा भार"], ULF: ["The pump ran without water", "पंप बिना पानी के चल रहा था"],
  OSF: ["Voltage too high at the input", "बिजली का दबाव ज़्यादा"], USF: ["Voltage too low at the input", "बिजली का दबाव कम"], OBF: ["Voltage too high inside the drive", "ड्राइव के अंदर दबाव ज़्यादा"],
  OPF1: ["One motor wire is loose", "मोटर का एक तार निकला है"], OPF2: ["The motor wires are loose", "मोटर के तार निकले हैं"], OCF: ["Too much current", "करंट ज़्यादा"],
  SCF1: ["Short circuit in the motor", "मोटर में शॉर्ट सर्किट"], SCF3: ["Current leaks to the ground", "ज़मीन में करंट"], FCF1: ["A contactor is stuck", "स्विच चिपक गया"], FCF2: ["A contactor did not close", "स्विच नहीं लगा"],
  PHF: ["The drive lost part of its supply", "ड्राइव को पूरी बिजली नहीं मिली"], SOF: ["The motor ran too fast", "मोटर बहुत तेज़"],
};
export const faultInWords = (code: string, hindi = false) => WORDS[code]?.[hindi ? 1 : 0] ?? null;
