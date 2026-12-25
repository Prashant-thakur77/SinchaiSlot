"use client";

import Link from "next/link";
import { Shell } from "@/components/Shell";
import { ErrorNote } from "@/components/ui";
import { useApi, useCanon } from "@/lib/api";
import { setTour, TOUR } from "@/lib/tour";
import { oneName } from "@/lib/words";

const MORE: [string, string, string][] = [
  ["/drive#changeover", "For engineers", "One Altivar Solar drive switches between the pump, the mill and the cutter. Make a contactor stick and see what stops it."],
  ["/lab", "The numbers", "Three findings, how each was measured, and what did not help."],
  ["/ledger", "The receipts", "Every run leaves one. Change a receipt and see it caught."],
];

type Doc = { found: number; portal_found: number };

export default function JudgePage() {
  const { error } = useApi<object>("/api/numbers");
  const { data: doc } = useApi<Doc>("/api/doctor");
  const { data: sc } = useApi<{ districts: unknown[] }>("/api/scale");
  const canon = useCanon();
  const n = canon?.numbers;
  const t = (k: string) => oneName(n?.[k]?.text ?? "…");
  const pct = (x: number) => `${Math.round(x * 100)}%`;
  const rows: { name: string; claim: string; go: [string, string][]; limit: string }[] = [
    {
      name: "Problem and idea", claim: `The solar pump of a farmers' group in Samastipur ran ${(n?.group_pump?.value as number[] | undefined)?.[0] ?? "…"} hours in a year, while the same pumps around it ran up to ${n?.group_pump?.beside?.at(-1) ?? "…"}. SinchaiSlot gives a shared pump what it lacked: book by missed call, pay for the water you get, hear a clear no when the sun is not enough, let the mill use what is left, and let whoever runs the pump earn from it.`,
      go: [["/", "Follow Ramesh's day"], ["/phone", "Give a missed call"]],
      limit: "Ramesh is a made-up farmer. The Maithili and Bhojpuri wording still needs a native speaker.",
    },
    {
      name: "Architecture and design", claim: `One Altivar Solar drive runs and measures three motors. Our box beside it keeps the paid plan when the network fails, and the pump stops by itself when the box fails. ${n?.firmware ? `${t("firmware")}.` : ""} Nothing is booked without a clear yes.`,
      go: [["/drive#changeover", "Switch the drive from pump to mill"], ["/drive", "Stop the drive and find the fault"], ["/trace", "Read every step the assistant took"]],
      limit: "The drive is simulated from Schneider's register map and manuals. No hardware has been run.",
    },
    {
      name: "Impact, measured", claim: `Compared with what people do today, not with nothing. The simulation was tested on real logs first: ${t("field_check")}. Then everybody got the same mill and cutter, to see what the planning alone does.`,
      go: [["/lab", "See the comparison and its limits"], ["/lab#first-pump", "What the first real season should show"]],
      limit: "Our three rules decide who can rely on the water, and a notebook keeps them as well as our software. The software is for groups with nobody to keep it. An owner who sells by the hour and buys a mill earns more than with us, so our first customers are groups and owners who sell nothing yet.",
    },
    {
      name: "Feasible and affordable", claim: `Nobody has to begin with the big kit. Step one is a box beside the controller that is on the wall already: ${t("first_kit")}. Step two is the Altivar Solar drive with a mill and a cutter: ${t("step_two")}. Even before that, ${n?.payback?.notebook_text ?? "…"}. Payback of step one: ${t("slow_start")}; ${n?.payback?.two_text ?? "…"}. Try ${sc?.districts.length ?? "several"} districts with their own sun, your prices and your doubts.`,
      go: [["/rollout", "Change the costs"], ["/drive#retrofit", "Use another maker's drive"], ["/drive#doctor", "Find a fault early"]],
      limit: `No supplier quote yet, and no pump found yet. Where farm power has arrived, electric water is cheaper than ours.${doc ? ` The fault finder (${pct(doc.found)} of slow faults found, against ${pct(doc.portal_found)} for a daily energy alert) is tested on simulated faults only.` : ""}`,
    },
    {
      name: "Sustainability", claim: `Diesel not burned: ${t("diesel_per_ha")}. Groundwater: ${t("groundwater")}; where groundwater is short the limit is lower, and bookings above it are refused. No field gets more water than its crop needs.`,
      go: [["/ledger", "Check the receipts yourself"], ["/cluster", "Three pumps, one water table"]],
      limit: "The limit comes from district figures. A village needs its own reading before a pilot.",
    },
  ];
  return (
    <Shell title="90-second tour">
      {!canon && <ErrorNote error={error} />}
      <section aria-labelledby="t-tour">
        <h2 id="t-tour" className="h-lead">Four stops, 90 seconds: a no, a yes, a cloud, and your own phone</h2>
        <p className="mt-2 max-w-[62ch] text-[17px] leading-relaxed text-fog">A bar at the foot of the page says what to press and leads to the next stop. You have a village of your own: nothing you press disturbs anybody else.</p>
        <Link href={TOUR[0].href} onClick={() => setTour(0)} className="mt-5 inline-flex min-h-12 items-center rounded-full bg-ink px-7 text-[17px] font-medium text-paper hover:bg-fog">Start the tour</Link>
        <ol className="mt-7 grid gap-x-8 gap-y-5 sm:grid-cols-2 xl:grid-cols-4">
          {TOUR.map((s, i) => (
            <li key={s.where}>
              <Link href={s.href} onClick={() => setTour(i)} className="block border-t-2 border-ink/70 pt-3 hover:border-sun">
                <span className="num text-[14px] text-sun-ink">{s.at}</span>
                <span className="block text-[18px] font-semibold text-ink">{s.where}</span>
                <span className="mt-1.5 block text-[15px] font-medium leading-snug text-fog">{s.press}</span>
                <span className="mt-1.5 block text-[14px] leading-snug text-mist">{s.look}</span>
              </Link>
            </li>
          ))}
        </ol>
      </section>
      <section id="more" aria-labelledby="t-more" className="mt-12 scroll-mt-28">
        <h2 id="t-more" className="h-lead">What would you like to see next?</h2>
        <ul className="mt-4 grid gap-4 md:grid-cols-3">
          {MORE.map(([href, who, what]) => (
            <li key={href}>
              <Link href={href} className="block h-full rounded-[20px] border border-soil bg-night-2 px-5 py-4 hover:border-ink">
                <span className="block text-[19px] font-semibold">{who}</span>
                <span className="mt-1 block text-[15px] leading-snug text-fog">{what}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
      <h2 id="questions" className="h-lead mt-12 scroll-mt-28">Five questions, and where to look</h2>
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
      <p className="border-t border-soil pt-5 text-[15px] text-mist">Pressed the wrong thing? Reset starts the day again. <span className="max-md:hidden">It is at the top of every page.</span><span className="md:hidden">It is under Menu.</span></p>
    </Shell>
  );
}
