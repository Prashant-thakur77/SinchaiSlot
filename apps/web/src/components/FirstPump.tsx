"use client";

import { fmt, useApi } from "@/lib/api";

type Range = { low: number; middle: number; high: number };
type Pilot = {
  season: string;
  village_years: number;
  expected: Record<string, Range>;
  chance_to_see_the_difference: Record<string, number>;
  chance_when_each_pump_changes_sides: Record<string, number>;
  days_left_out_after_a_change: number;
};

const tens = (v: number) => fmt.n(Math.round(v / 10) * 10);
const ROWS: [string, string, (v: number) => string, string][] = [
  ["pump_h", "Hours the pump runs", tens, "the controller's log, from the energy meter"],
  ["m3", "Water pumped, m³", tens, "water meter on the pipe"],
  ["requests", "Waterings asked for", tens, "missed calls, also those refused"],
  ["finished", "Of these, finished in time", (v) => fmt.pct(v), "receipts, and calls to ten farmers a week"],
  ["promises_kept", "Promises kept", (v) => fmt.pct(v), "each promise against its receipt"],
  ["paid_rs", "Farmers pay for water, ₹", (v) => fmt.n(Math.round(v / 1000) * 1000), "the cash book and the payment app"],
];
const SIZES = ["6", "8", "10", "12"];

/** What the first real season should show, and how many pumps a fair trial needs. Both from `make pilot`. */
export function FirstPump() {
  const { data: p } = useApi<Pilot>("/api/pilot");
  if (!p) return <p className="text-[15px] text-mist">The expected numbers are being fetched.</p>;
  const itself = p.chance_when_each_pump_changes_sides, halves = p.chance_to_see_the_difference;
  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
      <div>
        <table className="w-full text-left">
          <thead className="text-[14px] text-mist">
            <tr><th scope="col" className="py-2 pr-3 font-normal">{p.season}</th><th scope="col" className="px-3 font-normal">We expect</th><th scope="col" className="pl-3 font-normal">The village says</th></tr>
          </thead>
          <tbody>
            {ROWS.filter(([k]) => p.expected[k]).map(([k, label, f, how]) => (
              <tr key={k} className="border-t border-soil align-baseline">
                <th scope="row" className="py-3 pr-3 font-normal"><span className="block text-[16px] font-semibold leading-snug">{label}</span><span className="block text-[14px] leading-snug text-mist">{how}</span></th>
                <td className="num whitespace-nowrap px-3 text-[17px] font-semibold md:text-[20px]">{f(p.expected[k].low)} to {f(p.expected[k].high)}</td>
                <td className="pl-3 text-[14px] text-mist">not yet</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 max-w-[65ch] text-[14px] text-mist">Eight in ten of {p.village_years} simulated village-years fall inside these limits. A season outside them means that we were wrong about this village, and the plan says what happens then.</p>
      </div>
      <figure>
        <figcaption className="text-[16px] leading-relaxed text-fog">
          One good season could just be a good village. How likely is a trial to show that planning finishes more fields than selling by the hour?
        </figcaption>
        <ul className="mt-5 flex flex-col gap-4" role="list">
          {SIZES.map((n) => (
            <li key={n} className="grid grid-cols-[84px_minmax(0,1fr)] items-center gap-3">
              <span className={`text-[15px] ${n === "12" ? "font-semibold" : "text-fog"}`}>{n} pumps</span>
              <span className="flex flex-col gap-1">
                <Bar v={itself[n]} color="var(--water)" what="each pump compared with itself" strong={n === "12"} />
                <Bar v={halves[n]} color="var(--soil)" what="half against half" />
              </span>
            </li>
          ))}
        </ul>
        <div className="mt-4 flex flex-col gap-1 text-[14px] text-fog">
          <span><span className="mr-2 inline-block h-3 w-3 rounded-sm align-[-1px]" style={{ background: "var(--water)" }} aria-hidden />each pump changes sides every fortnight and is compared with itself</span>
          <span><span className="mr-2 inline-block h-3 w-3 rounded-sm align-[-1px]" style={{ background: "var(--soil)" }} aria-hidden />half of the pumps planned, half by the hour</span>
        </div>
        <p className="mt-4 text-[15px] leading-relaxed">The first pump gets step one, without a mill. Then twelve pumps change sides every fortnight, because six against six would show the difference in about {Math.round(halves["12"] * 10)} trials of ten.</p>
      </figure>
    </div>
  );
}

function Bar({ v, color, what, strong = false }: { v: number; color: string; what: string; strong?: boolean }) {
  return (
    <span className="flex items-center gap-2">
      <span className="h-4 rounded-sm" style={{ width: `calc(${v * 100}% - ${v * 52}px)`, background: color }} aria-hidden />
      <span className={`num text-[14px] ${strong ? "font-semibold" : "text-fog"}`}>{fmt.pct(v)}<span className="sr-only"> {what}</span></span>
    </span>
  );
}
