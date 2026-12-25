// The pages use one name for each thing; some sentences of the server still use an older one.
const NAMES: [RegExp, string][] = [
  [/\bPump Doctor\b/g, "Fault finder"], [/\bEdge controller\b/g, "Our box:"], [/\bthe Edge\b/g, "the box"], [/\bEdge\b/g, "Box"], [/\bcontroller rules hold on the real firmware\b/g, "rules of the box hold in its real program"],
  [/\bOur controller\b/g, "Our box"], [/\bour controller\b/g, "our box"], [/ \((?:Saur Mitra|simulated)\)$/, ""], [/\bSaur Mitra\b/g, "operator"], [/\bSaur Pump\b/g, "solar pump"], [/\bthe platform\b/g, "our box"], [/\bCO2 avoided\b/g, "CO₂ not released"],
  [/\bbudget cut-off\b/g, "groundwater limit"], [/\b(?:ground)?water budget\b/g, "groundwater limit"], [/\bthe cap(s?)\b/g, "the limit$1"], [/\bconfiguration(s?)\b/g, "setup$1"],
];
export const oneName = (s: string) => NAMES.reduce((t, [from, to]) => t.replace(from, to), s);
