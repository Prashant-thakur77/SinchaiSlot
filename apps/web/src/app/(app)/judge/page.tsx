"use client";

import Link from "next/link";
import { Shell } from "@/components/Shell";
import { ErrorNote } from "@/components/ui";
import { fmt, useApi, useNumbers } from "@/lib/api";
import type { Proof } from "@/lib/types";

type Doc = { found: number; portal_found: number };
type Policy = {
  cgwb: { district: string; category: string; extraction_stage_note: string; cluster_cap_mm: number; source: string; note: string };
  pm_kusum: { component_b: string; secondary_loads: string; water_service: string; nise_2026_spec: string };
};

export default function JudgePage() {
  const { data: p, error } = useApi<Proof>("/api/proof");
  const { data: doc } = useApi<Doc>("/api/doctor");
  const { data: sc } = useApi<{ districts: unknown[] }>("/api/scale");
  const { data: pol } = useApi<Policy>("/api/policy");
  const n = useNumbers();
  if (!p) return <Shell title="90-second tour"><ErrorNote error={error} /></Shell>;
  const D = p.policies.D, B = p.policies.B;
  const rows: { name: string; claim: string; go: [string, string][]; limit: string }[] = [
    {
      name: "Problem and idea", claim: "A shared solar pump sleeps most of the day while the next field burns diesel. Book water by missed call; give the spare sun to the mill.",
      go: [["/", "Follow Ramesh's day"], ["/phone", "Give a missed call and press 1"]],
      limit: "Personas are composites. Maithili and Bhojpuri wording still needs a native speaker.",
    },
    {
      name: "Architecture and design", claim: "The Altivar drive is both the hand and the meter. Plans keep running when the network does not, and no agent can spend water or money without a yes.",
      go: [["/drive#changeover", "Switch the drive from pump to mill"], ["/drive", "Break the drive and follow the fix"], ["/trace", "Read every agent step"]],
      limit: "The drive is simulated from the published register map and manuals. No hardware has been run.",
    },
    {
      name: "Impact, measured", claim: `${fmt.pct(D.solar_share_used.p50)} of the sun put to work (selling by the hour: ${fmt.pct(B.solar_share_used.p50)}; published pumps: ${n ? n.ceew_baseline.text : "…"}). Water at ${n ? n.price_solar.text : "…"} against diesel at ${n ? n.price_diesel.text : "…"}. ${n ? n.diesel_avoided.text : ""}, or ${n ? n.diesel_per_ha.text : "…"}. Simulated on weather years the models never saw.`,
      go: [["/lab", "See every band and the negative results"]],
      limit: `The extra loads make the ${n ? n.gain_from_loads.text.split(" ")[0] : "gain"}; against the same loads run greedily the planner adds ${n ? fmt.signedPct(n.planner_vs_greedy.value as number, 1) : "…"} energy. It adds fairness (Gini ${n ? n.fairness.text : "…"}) and the cap. Diesel avoided is level with selling by the hour, because the cap holds water back.`,
    },
    {
      name: "Feasible and affordable", claim: `Try ${sc?.districts.length ?? "several"} districts on their real sun, your own prices and your own doubts.${doc ? ` Slow pump faults found early: ${fmt.pct(doc.found)}, against ${fmt.pct(doc.portal_found)} for a daily-energy alert.` : ""}`,
      go: [["/rollout", "Change the costs"], ["/drive#retrofit", "Run it on another controller"], ["/drive#doctor", "Try the Pump Doctor"]],
      limit: `With a paid operator the owner earns ${fmt.rs(D.owner_fpo_income_rs.p50)}, less than the ${fmt.rs(B.owner_fpo_income_rs.p50)} from selling by the hour. It works when the owner or group runs it. No supplier quote for the kit yet.`,
    },
    {
      name: "Sustainability", claim: "The village's water budget is a hard limit, kept in every simulated season. Every litre carries a receipt anyone can verify.",
      go: [["/ledger", "Verify the whole chain"], ["/cluster", "Three pumps, one water table"]],
      limit: `${pol ? `${pol.cgwb.district} is assessed ${pol.cgwb.category} overall (~50–68% extraction stage); ` : ""}the ${pol?.cgwb.cluster_cap_mm ?? 450} mm cap depth and pilot-block category must still be confirmed on the exact pilot borewell.`,
    },
  ];
  const tour: { at: string; href: string; where: string; doThis: string; look: string }[] = [
    { at: "0:00", href: "/", where: "Home", doThis: "Read the first screen", look: `Ride-sharing for solar pumps: water first, the empty seats go to the mill and batteries. Water at ₹${n ? (n.price_solar.value as number).toFixed(2) : "…"}/m³ against diesel at ₹${n ? (n.price_diesel.value as number).toFixed(2) : "…"}.` },
    { at: "0:15", href: "/phone", where: "Farmer phone", doThis: "Press Missed call, then 1", look: "Saathi calls back in Maithili, sizes the water to the crop and books only after the yes." },
    { at: "0:35", href: "/twin", where: "Village twin", doThis: "Press Jump to 13:45 in the top bar", look: "A cloud arrives, the plan changes, and each farmer whose slot moved gets a call in their language." },
    { at: "0:55", href: "/drive#changeover", where: "Altivar drive", doThis: "Press Switch to flour mill", look: "Stop, 0 Hz, contactor open, configuration loaded, interlock, restart. Batteries sit on the DC side." },
    { at: "1:15", href: "/lab", where: "Proof lab", doThis: "Scroll to the ablations", look: "The loads make the energy gain; the planner makes access fair and keeps the groundwater cap." },
  ];
  return (
    <Shell title="90-second tour">
      <section aria-labelledby="t-tour" className="max-w-[980px]">
        <h2 id="t-tour" className="h-lead">Five stops, 90 seconds</h2>
        <ol className="mt-4 grid gap-3 md:grid-cols-5">
          {tour.map((t, i) => (
            <li key={t.href} className="flex flex-col rounded-[16px] border border-soil bg-night-2 p-4">
              <div className="num text-[13px] text-sun-ink">{t.at}</div>
              <Link href={t.href} className="mt-1 text-[17px] font-semibold text-ink underline-offset-4 hover:underline">{i + 1}. {t.where}</Link>
              <div className="mt-2 text-[14px] text-fog">{t.doThis}</div>
              <div className="mt-2 text-[13px] leading-snug text-mist">{t.look}</div>
            </li>
          ))}
        </ol>
        <p className="mt-3 text-[13px] text-mist">Each stop opens in English; Hindi names (Saathi, Rasid, Prayogshala) are shown as a second line in the menu.</p>
      </section>
      <h2 className="h-lead mt-10">Check it yourself</h2>
      <ol className="flex max-w-[980px] flex-col">
        {rows.map((r) => (
          <li key={r.name} className="grid gap-x-8 gap-y-3 border-t border-soil py-7 md:grid-cols-[220px_minmax(0,1fr)]">
            <h2 className="h-lead">{r.name}</h2>
            <div>
              <p className="text-[17px] leading-relaxed">{r.claim}</p>
              <p className="mt-4 flex flex-wrap gap-2.5">
                {r.go.map(([href, label]) => <Link key={label} href={href} className="inline-flex min-h-11 items-center rounded-full bg-sun px-5 text-[15px] font-medium text-ink hover:bg-sun-deep">{label}</Link>)}
              </p>
              <p className="mt-4 text-[14px] text-mist"><b className="font-semibold text-fog">What it does not show:</b> {r.limit}</p>
            </div>
          </li>
        ))}
      </ol>
      {pol && (
        <section aria-labelledby="t-policy" className="mt-8 max-w-[980px] rounded-[16px] border border-soil bg-night-2 p-5">
          <h2 id="t-policy" className="text-[18px] font-semibold text-ink">PM-KUSUM, NISE 2026 &amp; CGWB governance check</h2>
          <dl className="mt-3 grid gap-4 text-[14px] md:grid-cols-3">
            <div>
              <dt className="font-medium text-ink">PM-KUSUM &amp; USPC rules</dt>
              <dd className="mt-1 text-fog">{pol.pm_kusum.component_b} {pol.pm_kusum.secondary_loads}</dd>
            </div>
            <div>
              <dt className="font-medium text-ink">Shared water governance</dt>
              <dd className="mt-1 text-fog">{pol.pm_kusum.water_service}</dd>
            </div>
            <div>
              <dt className="font-medium text-ink">CGWB &amp; NISE 2026 spec</dt>
              <dd className="mt-1 text-fog">{pol.cgwb.extraction_stage_note} {pol.pm_kusum.nise_2026_spec}</dd>
            </div>
          </dl>
        </section>
      )}
      <p className="mt-6 border-t border-soil pt-5 text-[14px] text-mist">Pressed the wrong thing? Use Reset in the top bar; the demo day starts again for everyone.</p>
    </Shell>
  );
}
