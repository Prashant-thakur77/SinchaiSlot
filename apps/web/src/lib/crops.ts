/** Crops as each language of the village says them. */
export type Lang = "en" | "hi" | "mai" | "bho";
const CROPS: Record<string, Record<Lang, string>> = {
  wheat: { en: "wheat", hi: "गेहूँ", mai: "गहूम", bho: "गेहूँ" },
  maize: { en: "maize", hi: "मक्का", mai: "मकई", bho: "मकई" },
  paddy: { en: "paddy", hi: "धान", mai: "धान", bho: "धान" },
  potato: { en: "potatoes", hi: "आलू", mai: "अल्लू", bho: "आलू" },
  veg_summer: { en: "vegetables", hi: "सब्ज़ी", mai: "तरकारी", bho: "तरकारी" },
  fallow: { en: "nothing sown", hi: "परती", mai: "परती", bho: "परती" },
};
export const cropName = (crop: string | null | undefined, lang: Lang = "en") => (crop ? CROPS[crop]?.[lang] ?? crop.replaceAll("_", " ") : "");
/** How far the crop is, in words. */
export const stageName = (stage: string) => stage.replaceAll("_", " ");
