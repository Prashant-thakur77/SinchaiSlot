// The pages use one name for each thing; some sentences of the server still use an older one.
const NAMES: [RegExp, string][] = [
  [/\bPump Doctor\b/g, "Fault finder"], [/\bthe Edge\b/g, "the controller"], [/\bEdge\b/g, "Controller"],
  [/\bbudget cut-off\b/g, "groundwater limit"], [/\b(?:ground)?water budget\b/g, "groundwater limit"], [/\bthe cap(s?)\b/g, "the limit$1"], [/\bconfiguration(s?)\b/g, "setup$1"],
];
export const oneName = (s: string) => NAMES.reduce((t, [from, to]) => t.replace(from, to), s);
