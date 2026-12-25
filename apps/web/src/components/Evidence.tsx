import { fmt, type Canon } from "@/lib/api";
import type { Payback, Proof, SizeRow, SlowStart } from "@/lib/types";

type Row = { label: string; note: string };
type Cells = Record<string, { value: number; text: string }>;

/** The one table of the project: the same pump, run three ways. */
export function CompareTable({ canon, big = false }: { canon: Canon; big?: boolean }) {
  return <WaysTable ways={canon.ways} order={["A", "B", "D"]} rows={canon.compare} caption="One pump in one year, run in three ways" big={big} id="compare" />;
}

/** The harder question: give every way of selling the same pump, mill and cutter. What is left is the way of selling. */
export function SameMachines({ canon }: { canon: Canon }) {
  const { ways, rows } = canon.same_machines;
  return <WaysTable ways={ways} order={["B+loads", "C+loads", "N", "D"]} rows={rows} caption="The same pump, mill and cutter, run in four ways" id="same-machines" mark="Fields left half watered" />;
}

/** The seven real pumps and one small group: who gains from the planning depends on the land in reach. */
export function Sizes({ rows }: { rows: SizeRow[] }) {
  const cells = rows.map((r) => ({
    label: `${r.ha} ha, ${r.families} families`, note: r.pump === "small group" ? "a small group" : "",
    ...Object.fromEntries(["B", "C+loads", "D"].map((w) => [w, { text: fmt.pct(r.finished[w]) }])),
  }));
  return <WaysTable ways={{ B: "By the hour", "C+loads": "Plain queue", D: "SinchaiSlot" }} order={["B", "C+loads", "D"]} rows={cells as unknown as Row[]} caption="Fields finished in time, by the land within reach of the pump" id="sizes" />;
}

/** From a notebook to the full kit: what each step costs, brings and takes to pay back. */
export function Steps({ rows }: { rows: Payback[] }) {
  const show: [string, string, string][] = [
    ["notebook", "A mechanical water meter, a phone and a notebook", "The three rules, kept by hand"],
    ["first", "Step one: our box beside the old controller", "Bookings by phone, receipts, a plan that follows the sky"],
    ["first_hired", "The same, and an operator gets a quarter of the sales", "For a group"],
    ["step_two", "Step two alone: Altivar Solar, mill and cutter", "The spare sun earns; for a pump whose controller has to be replaced"],
  ];
  const k = (x: number) => fmt.rs(Math.round(x / 1000) * 1000);
  const back = (y: number | null) => (y === null ? "never" : y < 1 ? `${Math.round(y * 12)} months` : `${y.toFixed(1)} years`);
  const cells = show.flatMap(([key, label, note]) => {
    const r = rows.find((x) => x.key === key);
    return r ? [{ label, note, rs: { text: k(r.rs) }, cash: { text: k(r.cash_rs) }, years: { text: back(r.years) } }] : [];
  });
  return <WaysTable ways={{ rs: "Price", cash: "Kept in a year", years: "Paid back in" }} order={["rs", "cash", "years"]} rows={cells as unknown as Row[]} caption="What each step costs and brings" id="steps" />;
}

export type Choice = { key: string; what: string; price: string; kit_rs: number; finished: number | null; group_text: string; farmers_save_rs: number | null };

/** What a group can do with its pump: the figures that decide the purchase stand together. */
export function Choices({ rows }: { rows: Choice[] }) {
  const k = (x: number) => fmt.rs(Math.round(x / 1000) * 1000);
  const cells = rows.map((r) => ({
    label: r.what, note: r.key === "contract" ? "agreed in 2017-18" : `${r.price}${r.kit_rs ? `; it buys ${k(r.kit_rs)} of equipment` : "; it buys nothing"}`,
    finished: { text: r.finished === null ? "–" : fmt.pct(r.finished) }, group: { text: r.group_text.split(",").slice(0, r.key === "contract" ? 2 : undefined).join(",") },
    save: { text: r.farmers_save_rs === null ? "–" : k(r.farmers_save_rs) },
  }));
  return <WaysTable ways={{ finished: "Fields finished", group: "The group keeps a year", save: "The families save" }} order={["finished", "group", "save"]} rows={cells as unknown as Row[]} caption="What a group can do with its pump, and what it keeps" id="choices" />;
}

/** Step one again, while the buyers are still coming. */
export function Buyers({ rows }: { rows: SlowStart[] }) {
  const back = (y: number | null) => (y === null || y > 30 ? "never" : `${y.toFixed(1)} years`);
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
  const k = (x: number) => fmt.rs(Math.round(x / 1000) * 1000);
  const cells = rows.map((r) => ({
    label: cap(r.buyers), note: `The owner keeps ${k(r.owner_cash_rs)} a year; ${r.hired_cash_rs > 0 ? k(r.hired_cash_rs) : "nothing"} with an operator`,
    owner: { text: back(r.owner_years) }, hired: { text: back(r.hired_years) },
  }));
  return <WaysTable ways={{ owner: "The owner runs the pump", hired: "An operator gets a quarter of the sales" }} order={["owner", "hired"]} rows={cells as unknown as Row[]} caption="Step one paid back in, by how many buyers come" id="buyers-coming" />;
}

/** `mark` names the row that explains the difference between the columns; then no column is coloured, only that row. */
function WaysTable({ ways, order: wanted, rows, caption, id, big = false, mark }: { ways: Record<string, string>; order: string[]; rows: Row[]; caption: string; id: string; big?: boolean; mark?: string }) {
  const order = wanted.filter((w) => ways[w]); // a server that is one version older may not know every way of selling yet
  const [row, across] = {
    2: ["grid grid-cols-2 md:grid-cols-[minmax(0,1.5fr)_repeat(2,minmax(0,1fr))]", "col-span-2"],
    3: ["grid grid-cols-3 md:grid-cols-[minmax(0,1.5fr)_repeat(3,minmax(0,1fr))]", "col-span-3"],
    4: ["grid grid-cols-4 md:grid-cols-[minmax(0,1.5fr)_repeat(4,minmax(0,1fr))]", "col-span-4"],
  }[order.length] as [string, string];
  return (
    <table className="block w-full" role="table" data-testid={id}>
      <caption className="sr-only">{caption}</caption>
      <thead className="block" role="rowgroup">
        <tr className={`${row} text-[14px] leading-tight md:text-[15px]`} role="row">
          <td className="hidden md:block" role="cell" />
          {order.map((w) => (
            <th key={w} role="columnheader" scope="col" className={`px-2 py-3 text-left align-bottom font-semibold md:px-4 ${w === "D" ? (mark ? "text-ink" : "rounded-t-[14px] bg-sun/35 text-ink") : "text-fog"}`}>{ways[w]}</th>
          ))}
        </tr>
      </thead>
      <tbody className="block" role="rowgroup">
        {rows.map((r, i) => (
          <tr key={r.label} data-marked={r.label === mark || undefined} className={`${row} items-stretch border-t border-soil ${r.label === mark ? "rounded-[14px] bg-sun/45" : ""}`} role="row">
            <th role="rowheader" scope="row" className={`${across} pt-3 text-left font-normal md:col-span-1 md:py-4 md:pr-4 ${r.label === mark ? "px-2 md:pl-4" : ""}`}>
              <span className={`block font-semibold leading-snug ${big ? "text-[17px] md:text-[19px]" : "text-[16px]"}`}>{r.label}</span>
              <span className={`mt-0.5 block text-[14px] leading-snug ${r.label === mark ? "text-ink" : "text-mist"}`}>{r.note}</span>
            </th>
            {order.map((w) => (
              <td key={w} role="cell" className={`num flex items-center px-2 py-2.5 md:px-4 ${big ? "text-[20px] md:text-[30px]" : "text-[18px] md:text-[22px]"} ${r.label === mark ? "font-semibold text-ink" : mark ? (w === "D" ? "font-semibold text-ink" : "text-mist") : w === "D" ? `bg-sun/20 font-semibold text-ink md:bg-sun/35 ${i === rows.length - 1 ? "rounded-b-[14px]" : ""}` : "text-mist"}`}>{(r as unknown as Cells)[w]?.text ?? "–"}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// A half goes to the even number, as in the README: 990.5 is 990 and 813.5 is 814 in both.
const hours = (v: number) => fmt.n(Math.abs(v % 1) === 0.5 ? 2 * Math.round(v / 2) : Math.round(v));

/** Hours sold by seven real pumps, next to what the simulation says for the same year. */
export function RealPumps({ p }: { p: Proof }) {
  const pumps = p.field_check.pumps;
  const max = Math.max(...pumps.flatMap((x) => [x.logged_h, x.simulated_h]));
  return (
    <figure>
      <ul className="flex flex-col gap-3" role="list">
        {pumps.map((x) => (
          <li key={x.pump} className="grid grid-cols-[64px_minmax(0,1fr)] items-center gap-x-3">
            <span className="text-[15px]">Pump {x.pump}</span>
            <span className="flex flex-col gap-1">
              {([["logged", x.logged_h, "bg-leaf-deep"], ["simulated", x.simulated_h, "bg-sun"]] as const).map(([what, h, colour]) => (
                <span key={what} className="flex items-center gap-2">
                  <span className={`h-3.5 rounded-r-md ${colour}`} style={{ width: `calc(${(h / max) * 100}% - ${((h / max) * 72).toFixed(0)}px)` }} aria-hidden />
                  <span className="num text-[14px] leading-none text-fog">{hours(h)}<span className="sr-only"> hours {what}</span></span>
                </span>
              ))}
            </span>
          </li>
        ))}
      </ul>
      <figcaption className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[14px] text-fog">
        <span><span className="mr-2 inline-block h-3 w-3 rounded-sm bg-leaf-deep align-[-1px]" aria-hidden />hours sold in a year, from the seller&apos;s log, 2017-18</span>
        <span><span className="mr-2 inline-block h-3 w-3 rounded-sm bg-sun align-[-1px]" aria-hidden />hours sold, our simulation on the same sun and rain</span>
      </figcaption>
    </figure>
  );
}

const SERVED: [string, string, string][] = [
  ["full_service_share", "finished in time", "var(--water)"],
  ["half_watered_share", "left half watered", "var(--rose)"],
  ["no_solar_share", "no solar water", "var(--soil)"],
];

/** What became of every request, for each way of running the pump. */
export function Served({ p, rows }: { p: Proof; rows: [string, string][] }) {
  return (
    <figure>
      <ul className="flex flex-col gap-4" role="list">
        {rows.filter(([k]) => p.policies[k]).map(([k, name]) => {
          const v = SERVED.map(([key]) => p.policies[k][key].p50);
          const sum = v.reduce((a, b) => a + b, 0) || 1;
          return (
            <li key={k}>
              <div className={`flex items-baseline justify-between gap-3 text-[15px] ${k === "D" ? "font-semibold" : "text-fog"}`}><span>{name}</span><span className="num">{fmt.pct(v[0])} finished</span></div>
              <div className="mt-1.5 flex h-8 gap-[2px] overflow-hidden rounded-md" role="img" aria-label={SERVED.map(([, label], i) => `${fmt.pct(v[i])} ${label}`).join(", ")}>
                {SERVED.map(([key, , col], i) => (
                  <span key={key} className="num flex items-center overflow-hidden pl-2 text-[14px] text-ink" style={{ width: `${(v[i] / sum) * 100}%`, background: col }}>{v[i] >= 0.05 && <span className={v[i] < 0.09 ? "max-sm:hidden" : ""}>{fmt.pct(v[i])}</span>}</span>
                ))}
              </div>
            </li>
          );
        })}
      </ul>
      <figcaption className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[14px] text-fog">
        {SERVED.map(([key, label, col]) => <span key={key}><span className="mr-2 inline-block h-3 w-3 rounded-sm align-[-1px]" style={{ background: col }} aria-hidden />{label}</span>)}
      </figcaption>
    </figure>
  );
}

const WORST = 8;
/** One assumption changed at a time: what the owner keeps, and how many fields are finished. The worst first. */
export function WhatIf({ p }: { p: Proof }) {
  const base = p.headline.owner_cash_D;
  const rows = [...p.what_if].sort((a, b) => a.owner_cash_rs - b.owner_cash_rs);
  const max = Math.max(base, ...rows.map((r) => r.owner_cash_rs)) * 1.02;
  const rs = (v: number) => `₹${fmt.n(Math.round(v / 1000) * 1000)}`;
  const show = (r: (typeof rows)[number]) => (
    <li key={r.group + r.point} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 border-t border-soil py-2.5 md:grid-cols-[minmax(0,290px)_minmax(0,1fr)_80px_110px]">
      <span className="text-[14px] leading-snug"><b className="font-semibold">{r.group}:</b> <span className="text-fog">{r.point}</span></span>
      <span className="relative order-3 col-span-2 h-4 rounded-sm bg-night-3/70 md:order-none md:col-span-1" aria-hidden>
        <span className="absolute inset-y-0 left-0 rounded-sm" style={{ width: `${Math.max(0, r.owner_cash_rs / max) * 100}%`, background: r.owner_cash_rs < base ? "var(--rose)" : "var(--leaf)" }} />
        <span className="absolute inset-y-[-4px] w-[2px] bg-ink" style={{ left: `${(base / max) * 100}%` }} />
      </span>
      <span className="num text-right text-[15px] font-medium">{rs(r.owner_cash_rs)}</span>
      <span className="num hidden text-right text-[14px] text-mist md:block">{r.full_service_share === undefined ? "" : `${fmt.pct(r.full_service_share)} finished`}</span>
    </li>
  );
  return (
    <div>
      <p className="mb-3 text-[15px] text-fog">The dark line is the published case: the owner keeps about {rs(base)} a year and {fmt.pct(p.headline.finished_D)} of fields are finished.</p>
      <ul className="flex flex-col" role="list">{rows.slice(0, WORST).map(show)}</ul>
      <details className="border-t border-soil">
        <summary className="flex min-h-12 cursor-pointer items-center text-[15px] text-fog underline underline-offset-4">The other {rows.length - WORST}, up to the best case</summary>
        <ul className="flex flex-col" role="list">{rows.slice(WORST).map(show)}</ul>
      </details>
    </div>
  );
}
