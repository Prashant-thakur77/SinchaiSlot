/** The demo day's cloud: when the planner notices it, how far to run so that everybody has been called, and when it has gone. */
export const CLOUD = { at: "11:30", until: "11:40", over: "17:00" };
export const RAMESH = "H01";
/** The page event that plays the cloud scene once more. */
export const AGAIN = "cloud-again";

/** A time as people say it: 13:30 is 1:30 pm. Tables keep the clock of the screen. */
export const spoken = (t: string) => {
  const h = Number(t.slice(0, 2));
  return `${((h + 11) % 12) + 1}:${t.slice(3, 5)} ${h < 12 ? "am" : "pm"}`;
};
export const shortDate = (iso: string) => new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
export const longDate = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

/** An English sentence of the server, with times and money written the way every page writes them. */
export const plain = (s: string) =>
  s.replace(/\b([01]\d|2[0-3]):[0-5]\d\b/g, (t) => spoken(t)).replace(/([ap]m)-(?=\d)/g, "$1–").replace(/\bRs\.? ?(?=\d)/g, "₹").replace(/\bCO2\b/g, "CO₂").replace(/\bm3\b/g, "m³");
