"use client";

import Link from "next/link";
import { CompareTable } from "@/components/Evidence";
import { Shell } from "@/components/Shell";
import { ErrorNote } from "@/components/ui";
import { useApi, useCanon } from "@/lib/api";

type Doc = { found: number; portal_found: number };

export default function JudgePage() {
  const { error } = useApi<object>("/api/numbers");
  const { data: doc } = useApi<Doc>("/api/doctor");
  const { data: sc } = useApi<{ districts: unknown[] }>("/api/scale");
  const canon = useCanon();
  const n = canon?.numbers;
  const t = (k: string) => n?.[k]?.text ?? "…";
  const pct = (x: number) => `${Math.round(x * 100)}%`;
  const rows: { name: string; claim: string; go: [string, string][]; limit: string }[] = [
    {
      name: "Problem and idea", claim: `A solar pump given to one farmer in Bihar runs ${t("hours_today")}, while the farmer next door hires a diesel pump. SinchaiSlot lets the neighbours share it: book by missed call, pay for the water you get, and let the mill use what is left of the sun.`,
      go: [["/", "Follow Ramesh's day"], ["/phone", "Give a missed call"]],
      limit: "Ramesh is a made-up farmer. The Maithili and Bhojpuri wording still needs a native speaker.",
    },
    {
      name: "Architecture and design", claim: `One Altivar Solar drive runs and measures three motors. The controller keeps the paid plan when the network fails, and the pump stops by itself when the controller fails. ${n?.firmware ? `${n.firmware.text.charAt(0).toUpperCase()}${n.firmware.text.slice(1)}.` : ""} Nothing is booked without a clear yes.`,
      go: [["/drive#changeover", "Switch the drive from pump to mill"], ["/drive", "Break the drive and follow the fix"], ["/trace", "Read every step the assistant took"]],
      limit: "The drive is simulated from Schneider's register map and manuals. No hardware has been run.",
    },
    {
      name: "Impact, measured", claim: `Compared with what people do today, not with nothing. The simulation was tested first on the logs of seven real pumps: ${t("field_check")}.`,
      go: [["/lab", "See the comparison and its limits"], ["/lab#first-pump", "What the first real season should show"]],
      limit: "The planner adds no water; it decides who can rely on it. For an owner who already sells by the hour the money is about the same.",
    },
    {
      name: "Feasible and affordable", claim: `The kit goes on a pump that already stands there: ${t("kit")}, paid back in ${t("payback")}. Try ${sc?.districts.length ?? "several"} districts with their own sun, your prices and your doubts.`,
      go: [["/rollout", "Change the costs"], ["/drive#retrofit", "Use another maker's controller"], ["/drive#doctor", "Find a fault early"]],
      limit: `No supplier quote yet. Where farm power has arrived, electric water is cheaper than ours.${doc ? ` The fault finder (${pct(doc.found)} of slow faults found, against ${pct(doc.portal_found)} for a daily energy alert) is tested on simulated faults only.` : ""}`,
    },
    {
      name: "Sustainability", claim: `${t("diesel_per_ha")}. ${t("groundwater").charAt(0).toUpperCase()}${t("groundwater").slice(1)}; in a stressed block the cap is cut and bookings above it are refused. No field gets more water than its crop needs.`,
      go: [["/ledger", "Check the receipts yourself"], ["/cluster", "Three pumps, one water table"]],
      limit: "The cap comes from district figures. A village needs its own reading before a pilot.",
    },
  ];
  const tour: { at: string; href: string; where: string; doThis: string; look: string }[] = [
    { at: "0:00", href: "/", where: "Home", doThis: "Read the first screen", look: "Ride-sharing for solar pumps: water rides first, the empty seats go to the flour mill." },
    { at: "0:15", href: "/phone", where: "Farmer phone", doThis: "Press Missed call, 1, then Pay", look: "Saathi calls back in Maithili with a time and a price, and books only after a yes." },
    { at: "0:35", href: "/twin", where: "Village", doThis: "Press Cloud at 13:45", look: "A cloud comes, the plan is made again, and Saathi calls Ramesh with what changes for him." },
    { at: "0:55", href: "/drive#changeover", where: "Altivar drive", doThis: "Press Switch to flour mill", look: "Stop, standstill, contactor open, new settings, contactor closed, start." },
    { at: "1:15", href: "/lab", where: "Proof", doThis: "Look at the table and the seven pumps", look: "Three ways to run one pump, on a simulation tested against real logs." },
  ];
  return (
    <Shell title="90-second tour">
      {!canon && <ErrorNote error={error} />}
      <section aria-labelledby="t-tour">
        <h2 id="t-tour" className="h-lead">Five stops, 90 seconds</h2>
        <ol className="mt-4 grid gap-3 md:grid-cols-5">
          {tour.map((s, i) => (
            <li key={s.href}>
              <Link href={s.href} className="flex h-full flex-col rounded-[16px] border border-soil bg-night-2 p-4 transition-colors hover:border-ink/40 hover:bg-paper">
                <span className="num text-[14px] text-sun-ink">{s.at}</span>
                <span className="mt-1 text-[18px] font-semibold text-ink">{i + 1}. {s.where}</span>
                <span className="mt-2 text-[15px] font-medium leading-snug text-fog">{s.doThis}</span>
                <span className="mt-2 text-[14px] leading-snug text-mist">{s.look}</span>
              </Link>
            </li>
          ))}
        </ol>
      </section>
      {canon && (
        <section aria-labelledby="t-result" className="mt-12">
          <h2 id="t-result" className="h-lead mb-3">What changes in one year</h2>
          <CompareTable canon={canon} />
          <p className="mt-3 text-[14px] text-mist">Simulated: {t("sim_scale")}.</p>
        </section>
      )}
      <h2 className="h-lead mt-12">Five questions, and where to look</h2>
      <ol className="mt-3 flex flex-col">
        {rows.map((r) => (
          <li key={r.name} className="grid gap-x-8 gap-y-3 border-t border-soil py-7 md:grid-cols-[240px_minmax(0,1fr)]">
            <h3 className="text-[20px] font-semibold leading-tight">{r.name}</h3>
            <div>
              <p className="max-w-[72ch] text-[17px] leading-relaxed">{r.claim}</p>
              <p className="mt-4 flex flex-wrap gap-2.5">
                {r.go.map(([href, label]) => <Link key={label} href={href} className="inline-flex min-h-11 items-center rounded-full bg-sun px-5 text-[15px] font-medium text-ink hover:bg-sun-deep">{label}</Link>)}
              </p>
              <p className="mt-4 max-w-[72ch] text-[15px] text-mist"><b className="font-semibold text-fog">What it does not show:</b> {r.limit}</p>
            </div>
          </li>
        ))}
      </ol>
      <p className="border-t border-soil pt-5 text-[15px] text-mist">Pressed the wrong thing? Reset starts the day again. You have a village of your own, so nobody else is disturbed.</p>
    </Shell>
  );
}
