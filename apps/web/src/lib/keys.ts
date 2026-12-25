/** The keys a line of Saathi names, in English: "Press 1 for yes, 2 for no", "press 3 for those", "To ask nobody: press 0". */
export const keysOf = (en: string | null | undefined): string[] =>
  [...new Set([...(en ?? "").matchAll(/\bpress (\d)|\b(\d) for (?:yes|no)\b/gi)].map((m) => m[1] ?? m[2]))].sort((a, b) => (Number(a) || 10) - (Number(b) || 10));
