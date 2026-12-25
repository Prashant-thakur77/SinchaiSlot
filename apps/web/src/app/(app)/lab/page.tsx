"use client";

import Link from "next/link";
import { scaleLinear } from "d3-scale";
import { line } from "d3-shape";
import type { ReactNode } from "react";
import { FirmwarePanel } from "@/components/DesignPack";
import { Buyers, type Choice, Choices, CompareTable, RealPumps, SameMachines, Served, Sizes, Steps, WhatIf } from "@/components/Evidence";
import { FirstPump } from "@/components/FirstPump";
import { Shell } from "@/components/Shell";
import { ErrorNote, Panel, SourceTag } from "@/components/ui";
import { fmt, useApi, useCanon } from "@/lib/api";
import { longDate } from "@/lib/day";
import type { Band, Proof } from "@/lib/types";
import { oneName } from "@/lib/words";

type Score = { wrong_bookings: number; must_not_book: number; yes_understood: number; real_yes: number };
type Evals = {
  agent?: { cases: number; case_success: number; wrong_bookings: number; latency_ms_p50: number };
  first_heldout_run?: { cases: number; case_success: number; booking_success: number; wrong_booking_rate: number };
  consent?: { label: string; first_run: Record<string, Score>; now: Record<string, Score> };
  optimiser_benchmark?: { by_size: Record<string, { solve_s_median: number; solve_s_max: number; gap_max: number; binaries_median: number }> };
};

const STEPS: [string, string][] = [
  ["B", "Sold by the hour, first come first served"],
  ["B+loads", "The same, with a mill and a cutter"],
  ["C+loads", "Metered, with the same machines, first come first served"],
  ["N", "Our rules kept in a notebook, planned once in the morning"],
  ["D-no-promise", "SinchaiSlot without the promise rule"],
  ["D", "SinchaiSlot"],
  ["D-oracle", "SinchaiSlot if it knew the sun in advance"],
];

export default function LabPage() {
  const { data: p, error } = useApi<Proof>("/api/proof");
  const { data: ev } = useApi<Evals>("/api/evals");
  const canon = useCanon();
  const n = canon?.numbers;
  const cell = (rows: { label: string }[] | undefined, label: string, way: string) => (rows?.find((r) => r.label === label) as unknown as Record<string, { text: string }> | undefined)?.[way]?.text ?? "–";
  const FINISHED = "Farmers' fields finished in time";
  const sum = (r: Record<string, Score> | undefined, k: keyof Score) => Object.values(r ?? {}).reduce((a, x) => a + x[k], 0);
  return (
    <Shell title="Proof">
      <ErrorNote error={error} />
      {p && canon && n && (
        <div className="grid min-w-0 gap-12">
          <section aria-labelledby="p-compare">
            <Head id="p-compare" kicker="1. One 5 HP solar pump in one year, run three ways">{cell(canon.compare, FINISHED, "D")} of the fields are finished in time. Selling by the hour finishes {cell(canon.compare, FINISHED, "B")}.</Head>
            <CompareTable canon={canon} />
            <p className="mt-4 max-w-[75ch] text-[14px] text-mist">
              The middle of {p.setup.runs_per_policy} simulated years for each way: {p.setup.villages} villages built from {p.setup.real_pumps} real pumps, on the real weather of {p.setup.years.join(" and ")}. In {p.gains.full_service_D_vs_B.better_in} of {p.gains.full_service_D_vs_B.n} pairs more fields were finished than by selling hours. <SourceTag kind="real" /> weather and pump data, <SourceTag kind="simulated" /> bookings.
            </p>
          </section>

          {canon.same_machines && <section aria-labelledby="p-same">
            <Head id="p-same" kicker="2. Now everybody gets the same mill and cutter, and our rules a notebook">The rules make the difference, not the machines.</Head>
            <SameMachines canon={canon} />
            <p className="mt-4 max-w-[75ch] text-[16px] leading-relaxed text-fog">
              The marked row is the reason: whoever cannot be finished hears no at once, so hardly a field is left half watered. An owner who only wants money should sell hours and add the mill. The three rules finish the most fields, and a notebook keeps them as well as we do, without a fee. What the fee buys is the person who keeps the notebook: {n.fee_buys.text}. {n.fee_buys.how}.
            </p>
          </section>}

          <section aria-labelledby="p-real">
            <Head id="p-real" kicker="3. Can the simulation be trusted?">On seven real pumps it was {fmt.pct(p.field_check.predicted.mean_error_per_pump)} off on average.</Head>
            <div className="grid gap-8 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
              <RealPumps p={p} />
              <div className="flex flex-col gap-4 text-[16px] leading-relaxed text-fog">
                <p>Seven sellers in one Samastipur village logged every hour they sold. We gave the simulation their land, their buyers and that year&apos;s sun and rain.</p>
                <p><b className="num text-[22px] font-semibold text-ink">{p.field_check.predicted.correlation_of_hours_across_pumps.toFixed(2)}</b> correlation across the pumps; average error {fmt.pct(p.field_check.predicted.mean_error_per_pump)}, worst {fmt.pct(p.field_check.predicted.worst_error_per_pump)}. One number was fitted, to the total only.</p>
                <p>One check was not fitted at all: {n.hours_check.text}.</p>
                <p className="text-[14px] text-mist">Pump logs: <a className="underline underline-offset-4" href="https://prod-qt-images.s3.amazonaws.com/indiawaterportal/import/sites/default/files/iwp2/catalysing_competitive_solar_irrigation_service_markets_rahul_banerjee_and_dheeraj_kumar_gupta_iwmi_akrsp.pdf" target="_blank" rel="noreferrer">field paper, Table 4</a>.</p>
              </div>
            </div>
          </section>

          <section aria-labelledby="p-more" className="grid min-w-0 gap-4">
            <h2 id="p-more" className="h-lead">The other questions</h2>
            <Panel fold id="served" title="What does the planner do?" right="more fields finished with the same water">
            <div className="grid gap-8 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
              <Served p={p} rows={STEPS} />
              <div className="flex flex-col gap-4 text-[16px] leading-relaxed text-fog">
                <p>Half an irrigation is no use to a farmer, who still has to hire a diesel pump for the rest. So the planner promises only what the coming sun can finish, and says no at once to the others, who can still hire another pump in time.</p>
                <p><b className="num text-[22px] font-semibold text-ink">{fmt.pct(n.promises_kept.value as number)}</b> of its promises were kept.</p>
                <p>{cap(n.planner_fields.text)}. That was so in {n.planner_fields.better_in}. It is not done with more water: {n.planner_vs_queue.text}.</p>
                <p>{cap(n.gain_from_loads.text)}.</p>
              </div>
            </div>
            </Panel>
            <Panel fold id="size" title="Who needs it, and who does not?" right="a big group does, a small one does not">
            <Sizes rows={p.by_size} />
            <p className="mt-4 max-w-[75ch] text-[16px] leading-relaxed text-fog">{cap(n.size.text)}. The smallest row has as little land as the women in Muzaffarpur water today, who each run a 5 HP pump of their own: a plain queue serves them as well, and they do not need our box.</p>
            </Panel>
            <Panel fold id="cost" title="What does it cost to begin?" right="a notebook, then our box, then the Altivar Solar drive">
            {n.group_choices && <><Choices rows={n.group_choices.rows as Choice[]} />
              <p className="mb-10 mt-4 max-w-[75ch] text-[16px] leading-relaxed text-fog">For a group whose operator gets a quarter of the sales; the pipe is laid and there is no mill. Money is no reason to buy our box: at the same price the rules in a notebook cost the group nothing, and the box costs it about our fee. The lower price moves money from the group to the farmers. {n.group_choices.how}.</p></>}
            <h3 className="mb-4 text-[20px] font-semibold leading-snug">Against a pump that stands still today</h3>
            <Steps rows={p.money.payback} />
            <p className="mt-4 max-w-[75ch] text-[14px] text-mist">Where the pipe is laid, with every buyer from the first day and no loan. No supplier quote yet. <Link href="/rollout" className="underline underline-offset-4">Put in your own numbers</Link>.</p>
            {p.money.slow_start && <><h3 className="mt-10 mb-4 text-[20px] font-semibold leading-snug">Not every buyer comes on the first day. Step one is then paid back in</h3><Buyers rows={p.money.slow_start} /></>}
            <p className="mt-4 max-w-[75ch] text-[16px] leading-relaxed text-fog">Against the notebook step one is never paid back. It is for a group that has nobody to keep the notebook.</p>
            </Panel>
            <Panel fold id="if" title="What if we are wrong about one thing?" right="what the owner keeps then">
            <WhatIf p={p} />
            </Panel>
            <Panel fold id="first-pump" title="What should the first real pump show?" right="written down before anybody goes there">
            <FirstPump />
            <p className="mt-5"><a className="inline-flex min-h-11 items-center text-[16px] font-medium underline underline-offset-4" href="https://github.com/Prashant-thakur77/SinchaiSlot/blob/main/docs/pilot.md">The whole plan: the site, who does what, and what would prove us wrong</a></p>
            </Panel>
            <Panel fold id="limits" title="What does it not do?" right={`${canon.limits.length} things we found out against ourselves`}>
            <ul className="flex max-w-[80ch] list-disc flex-col gap-3 pl-5 text-[16px] leading-relaxed text-fog marker:text-terra">
              {canon.limits.slice(0, 6).map((t) => <li key={t}>{oneName(t)}</li>)}
            </ul>
            <details className="mt-4 max-w-[80ch]">
              <summary className="inline-flex min-h-11 cursor-pointer items-center text-[16px] font-medium underline underline-offset-4">{canon.limits.length - 6} more things we found out against ourselves</summary>
              <ul className="mt-3 flex list-disc flex-col gap-3 pl-5 text-[16px] leading-relaxed text-fog marker:text-terra">
                {canon.limits.slice(6).map((t) => <li key={t}>{oneName(t)}</li>)}
              </ul>
            </details>
            </Panel>

            <Panel fold id="consent" title="Does it ever book without a yes?" right={ev?.consent ? `${sum(ev.consent.first_run, "wrong_bookings")} times in ${sum(ev.consent.first_run, "must_not_book")} tries` : undefined}>
              {ev?.consent ? (
                <>
                  <p className="text-[16px] leading-relaxed"><b className="num text-[28px] font-semibold">{sum(ev.consent.first_run, "wrong_bookings")} of {sum(ev.consent.first_run, "must_not_book")}</b><br />sentences that were not a yes led to a booking. They were written, in four languages, by someone who had not seen the rule.</p>
                  <p className="mt-3 text-[15px] text-fog">Real yeses understood at once: {sum(ev.consent.first_run, "yes_understood")} of {sum(ev.consent.first_run, "real_yes")} at first, {sum(ev.consent.now, "yes_understood")} now. The others are asked again. A second question costs a key press; a wrong booking costs money.</p>
                </>
              ) : <p className="text-[15px] text-mist">{n.consent?.text}</p>}
              {ev?.agent && <p className="mt-3 text-[15px] text-fog">Full conversations: {fmt.pct(ev.agent.case_success, 1)} right of {ev.agent.cases}, {ev.agent.wrong_bookings} wrong bookings, {fmt.n(ev.agent.latency_ms_p50)} ms for an answer without internet.{ev.first_heldout_run && <> The first run, before two fixes, had {fmt.pct(ev.first_heldout_run.case_success, 1)} right and {fmt.pct(ev.first_heldout_run.booking_success, 1)} of the bookings, also with none wrong.</>}</p>}
            </Panel>
            <FirmwarePanel />
            <Panel fold id="forecast" title="How good is the solar forecast?" right={n.forecast_skill?.text}>
              <p className="text-[16px] leading-relaxed"><b className="num text-[28px] font-semibold">{fmt.n(p.forecast.sinchaislot_meta.mae_p50_w_m2)} W/m²</b><br />is how far it is off in an average hour. Using yesterday&apos;s sun is off by {fmt.n(p.forecast.persistence.mae_p50_w_m2)}. Tested on {fmt.n(p.forecast.n_test_hours)} daylight hours of {p.forecast.test_years.join(" and ")}, trained on {p.forecast.train_years.join(" and ")}.</p>
              <p className="mt-3 text-[14px] text-mist">Scored on its whole range (pinball loss, W/m²): ours {p.forecast.sinchaislot_meta.pinball_w_m2}, yesterday&apos;s sun {p.forecast.persistence.pinball_w_m2}, the usual sun for the date {p.forecast.climatology.pinball_w_m2}. The best single weather service, with the same correction, {p.forecast.base_icon_seamless.pinball_w_m2}. The range that should hold eight in ten hours holds {fmt.pct(p.forecast.sinchaislot_meta.p10_p90_coverage)}.</p>
            </Panel>
            <Panel fold id="weeks" title="One village, week by week" right="sun used, for three ways of running">{p.weekly_example?.D && <Weekly p={p} />}</Panel>
            <Panel fold id="all" title="Every way of running the pump, with its range" right="and how fast the planner is">
            <div className="grid min-w-0 gap-6">
              <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Every way of running the pump">
                <table className="num w-full min-w-[760px] text-[14px]">
                  <thead className="text-left text-[14px] text-mist"><tr><th className="py-2 font-normal">Middle (range of eight in ten years)</th><th className="font-normal">Sun used</th><th className="font-normal">Fields finished</th><th className="font-normal">Solar water, m³</th><th className="font-normal">Diesel not burned, L</th><th className="font-normal">Owner keeps, ₹</th></tr></thead>
                  <tbody>
                    {Object.entries(p.policies).map(([k, b]) => (
                      <tr key={k} className={`border-t border-soil ${k === "D" ? "font-semibold" : "text-fog"}`}>
                        <th scope="row" className="py-2 pr-3 text-left font-sans font-[inherit]">{ALL[k] ?? k}</th>
                        <td>{band(b.solar_share_used, true)}</td><td>{k === "A" ? "–" : band(b.full_service_share, true)}</td><td>{band(b.solar_m3)}</td><td>{band(b.diesel_l_avoided)}</td><td>{band(b.owner_cash_rs)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {ev?.optimiser_benchmark && (
                <p className="max-w-[80ch] text-[14px] text-mist">The planner: {Object.entries(ev.optimiser_benchmark.by_size).map(([size, r]) => `${size} bookings in ${r.solve_s_median.toFixed(1)} s`).join(", ")} (middle case); never more than {(Math.max(...Object.values(ev.optimiser_benchmark.by_size).map((r) => r.gap_max)) * 100).toFixed(1)}% from the proven best plan.</p>
              )}
              <p className="text-[14px] text-mist">One program counted every number on this page on {longDate(p.generated_at.slice(0, 10))}. For other prices and places, <Link href="/rollout" className="underline underline-offset-4">put in your own numbers</Link>.</p>
            </div>
            </Panel>
          </section>
        </div>
      )}
    </Shell>
  );
}

const ALL: Record<string, string> = {
  A: "Owner's own land only", B: "Sold by the hour", "B+loads": "Sold by the hour, with all machines", C: "Per m³, with a mill, first come", "C+loads": "Per m³, with all machines, first come", N: "Our rules in a notebook", D: "SinchaiSlot",
  "D-water-only": "SinchaiSlot without machines", "D-no-promise": "Without the promise rule", "D-persistence": "Planning on yesterday's sun",
  "D-oracle": "Knowing the sun in advance", "D-noisy": "With a spoiled forecast",
};
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function band(b?: Band, pct = false) {
  if (!b) return "–";
  const f = (x: number) => (pct ? fmt.pct(x) : fmt.n(x));
  return <>{f(b.p50)} <span className="font-normal text-mist">({f(b.p10)} to {f(b.p90)})</span></>;
}

function Head({ id, kicker, children }: { id: string; kicker: string; children: ReactNode }) {
  return (
    <div className="mb-5">
      <p className="text-[14px] text-mist">{kicker}</p>
      <h2 id={id} className="h-lead mt-1 max-w-[26em]">{children}</h2>
    </div>
  );
}

function Weekly({ p }: { p: Proof }) {
  const w = p.weekly_example;
  const W = 800, H = 280, pad = { l: 56, r: 10, t: 14, b: 40 };
  const n = w.D.week.length;
  const x = scaleLinear().domain([0, n - 1]).range([pad.l, W - pad.r]);
  const y = scaleLinear().domain([0, Math.max(...w.D.pv_kwh) * 1.05]).range([H - pad.b, pad.t]);
  const mk = (a: number[]) => line<number>().x((_, i) => x(i)).y((v) => y(v))(a) ?? "";
  const lines: [string, string, string][] = [["A", "Own land only", "var(--mist)"], ["B", "By the hour", "var(--chaff)"], ["D", "SinchaiSlot", "var(--sun-deep)"]];
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Solar energy used each week in one village, for three ways of running the pump">
        <path d={`${mk(w.D.pv_kwh)} L ${x(n - 1)} ${y(0)} L ${x(0)} ${y(0)} Z`} fill="var(--sun)" opacity="0.16" />
        {lines.filter(([k]) => w[k]).map(([k, , c]) => <path key={k} d={mk(w[k].useful_kwh)} fill="none" stroke={c} strokeWidth={k === "D" ? 3 : 1.8} strokeDasharray={k === "D" ? undefined : k === "B" ? "7 4" : "2 4"} />)}
        {y.ticks(4).map((t) => <text key={t} x={pad.l - 6} y={y(t) + 4} textAnchor="end" className="num text-[14px] max-md:text-[30px]" fill="var(--mist)">{t}</text>)}
        {w.D.week.map((d, i) => (i % 9 === 0 ? <text key={d} x={x(i)} y={H - 8} className="text-[14px] max-md:text-[30px]" fill="var(--mist)" textAnchor="middle">{new Date(d).toLocaleString("en-IN", { month: "short" })}</text> : null))}
      </svg>
      <figcaption className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[14px] text-mist">
        <span><span className="mr-1.5 inline-block h-3 w-3 rounded-sm bg-sun/30 align-[-1px]" aria-hidden />sun available, kWh a week</span>
        {lines.map(([k, name, c]) => <span key={k}><span className="mr-1.5 inline-block h-[3px] w-5 align-middle" style={{ background: c }} aria-hidden />{name}</span>)}
      </figcaption>
    </figure>
  );
}
