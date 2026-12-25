"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Shell } from "@/components/Shell";
import { Ask } from "@/components/Ask";
import { Btn, ErrorNote, Panel, SourceTag, Stat } from "@/components/ui";
import { fmt, getJSON, OPERATOR_TOKEN, postJSON, useApi } from "@/lib/api";
import { longDate, shortDate } from "@/lib/day";
import { faultInWords } from "@/lib/faults";
import { min } from "@/lib/plan";
import { oneName } from "@/lib/words";

type Health = { pump_id: string; status: "live" | "late" | "silent" | "stalled" | "never"; last_seen: string | null; minutes_since: number | null; reason_en: string; reason_hi: string; alert: boolean; source: string };
type Quality = { borewell: string; ec_dsm: number; tds_mg_l: number; restriction: "none" | "slight_moderate" | "severe"; label_en: string; label_hi: string; crops_ok: string[]; crops_at_risk: string[]; source: string };
type Pump = { pump_id: string; name: string; kwp: number; lon: number; lat: number; operator: string; plots: number; bookings_today: number; water_m3_p50: number; requested_m3: number; short_today: { booking_id: string; need_m3: number; expected_today_m3: number }[]; full_later: { booking_id: string; left_m3: number; expected_today_m3: number; full_by: string }[]; told_no: number; fault: string | null; live: boolean; health: Health; water_quality: Quality };
type Cluster = { day: string; clock: string; pumps: Pump[]; transmitting: number; context: { value: number; note: string } };
type Suggest = { pump_id: string; fault: string | null; suggestions: { booking_id: string; need_m3: number; expected_here_m3: number; to_pump: string; distance_m: number; expected_today_m3: number; slots: string | null }[] };
type Recharge = { extraction_m3_per_year: number; target_m3_per_year: number; period: string; cheapest: string | null; options: { kind: string; name_en: string; name_hi: string; m3_per_year_each: number; cost_rs_each: number; count: number; total_m3_per_year: number; total_cost_rs: number; rs_per_m3_year: number; source_kind: string }[] };
type Village = { plots: { features: { geometry: { coordinates: number[][][] }; properties: { plot_id: string; pump_id: string; crop: string; booking: string | null } }[] } };
type Bounds = { west: number; south: number; east: number; north: number; scene_date?: string };
type CropClass = { key: string; label: string; color: string };

const HEALTH: Record<Health["status"], string> = { live: "Yes", late: "Late", silent: "Gone quiet", stalled: "Stuck", never: "Not yet" };
const pumpName = (id: string) => `Pump ${id.slice(1)}`;
const QUAL: Record<Quality["restriction"], string> = { none: "text-leaf-ink", slight_moderate: "text-sun-ink", severe: "text-fault" };
const PUMP_COLOR: Record<string, string> = { P1: "#F2B33D", P2: "#5FB3E6", P3: "#9BC46A" };

/** Today's reports of a pump: a pulse for every half hour it reported, flat after it went quiet. The line itself is
 *  the whole day, so it is there before the first report. Drawn from the last report, not a raw signal. */
function Heartbeat({ h, clock }: { h: Health; clock: string }) {
  const now = min(clock);
  const last = h.last_seen ? min(h.last_seen.slice(11, 16)) : 0;
  const W = 240, x = (m: number) => (Math.min(Math.max(m - 360, 0), 720) / 720) * W;
  const beats = Array.from({ length: 24 }, (_, i) => 390 + i * 30).filter((m) => m <= now);
  const bad = h.status === "silent" || h.status === "stalled" || h.status === "never";
  const ink = bad ? "var(--fault)" : "var(--leaf-ink)";
  return (
    <svg viewBox={`0 0 ${W} 24`} className="my-1 h-7 w-full max-w-[240px]" aria-hidden>
      <path d={`M0 12H${W}`} stroke="var(--soil)" strokeWidth={1.4} />
      {beats.length > 0 && <path d={beats.reduce((d, m) => d + (m <= last ? `L${x(m) - 4} 12L${x(m) - 2} 3L${x(m)} 20L${x(m) + 2} 12` : `L${x(m)} 12`), "M0 12")} fill="none" stroke={ink} strokeWidth={1.4} strokeLinejoin="round" />}
      <circle cx={Math.max(x(now), 3)} cy={12} r={3} fill={ink} />
    </svg>
  );
}

function SiteMap({ pumps, village, bounds, layer, classes }: { pumps: Pump[]; village: Village | null; bounds: Bounds | null; layer: "true" | "crops"; classes: CropClass[] }) {
  const W = 1000;
  const H = 1000;
  const x = (lon: number) => ((lon - (bounds?.west ?? 0)) / ((bounds?.east ?? 1) - (bounds?.west ?? 0))) * W;
  const y = (lat: number) => (((bounds?.north ?? 1) - lat) / ((bounds?.north ?? 1) - (bounds?.south ?? 0))) * H;
  if (!bounds) return <div className="aspect-square w-full animate-pulse rounded-lg bg-night" />;
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="aspect-square w-full rounded-lg bg-night" role="img" aria-label="Sentinel-2 image of the site with the three pumps and their plots">
        <image href="/basemap/samastipur_s2_truecolor.png" x={0} y={0} width={W} height={H} preserveAspectRatio="none" opacity={layer === "true" ? 0.9 : 0.45} />
        {layer === "crops" && <image href="/basemap/samastipur_s2_crops.png" x={0} y={0} width={W} height={H} preserveAspectRatio="none" opacity={0.9} />}
        {village?.plots.features.map((f) => {
          const ring = f.geometry.coordinates[0];
          const d = ring.map(([lo, la], i) => `${i ? "L" : "M"}${x(lo).toFixed(1)},${y(la).toFixed(1)}`).join("") + "Z";
          return <path key={f.properties.plot_id} d={d} fill={PUMP_COLOR[f.properties.pump_id] ?? "var(--ink)"} fillOpacity={f.properties.booking ? 0.6 : 0.08} stroke={PUMP_COLOR[f.properties.pump_id] ?? "var(--ink)"} strokeOpacity={0.95} strokeWidth={1.6} strokeLinejoin="round" />;
        })}
        {pumps.map((p) => (
          <g key={p.pump_id} transform={`translate(${x(p.lon)},${y(p.lat)})`}>
            <circle r={70} fill="none" stroke={PUMP_COLOR[p.pump_id]} strokeOpacity={0.5} strokeDasharray="6 8" strokeWidth={2} />
            <circle r={16} fill={p.health.alert ? "#E5484D" : PUMP_COLOR[p.pump_id]} stroke="#0b1110" strokeWidth={4} />
            <text y={-26} textAnchor="middle" className="fill-white text-[30px] font-semibold" style={{ paintOrder: "stroke", stroke: "#0b1110", strokeWidth: 6 }}>{p.pump_id}</text>
          </g>
        ))}
      </svg>
      <p className="mt-2 text-[14px] text-mist">Real farmland near Pusa, Samastipur{bounds.scene_date ? `, seen by the Sentinel-2 satellite on ${longDate(bounds.scene_date)}` : ""}.</p>
      {layer === "crops" && (
        <>
          <ul className="mt-2 grid gap-x-4 gap-y-1 text-[14px] text-fog sm:grid-cols-2">{classes.map((c) => <li key={c.key} className="flex items-baseline gap-2"><span className="h-3 w-3 shrink-0 translate-y-0.5 rounded-sm" style={{ background: c.color }} />{c.label}</li>)}</ul>
          <p className="mt-2 text-[14px] text-mist">Worked out from a year of clear satellite pictures. The colours show seasons, not kinds of crop, and nobody has checked them in the field.</p>
        </>
      )}
    </div>
  );
}

export default function ClusterPage() {
  const { data, error, reload } = useApi<Cluster>("/api/cluster", 5000);
  const { data: village } = useApi<Village>("/api/village?pump=all");
  const { data: bounds } = useApi<Bounds>("/basemap/samastipur_s2_truecolor.json");
  const { data: crops } = useApi<{ classes: CropClass[] }>("/basemap/samastipur_s2_crops.json");
  const { data: c } = useApi<Record<string, { value: number } | undefined>>("/api/constants");
  const { data: recharge } = useApi<Recharge>("/api/cluster/recharge");
  const [layer, setLayer] = useState<"true" | "crops">("true");
  const [sugg, setSugg] = useState<Suggest | null>(null);
  const [pending, setPending] = useState<Suggest["suggestions"][number] | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const totals = useMemo(() => {
    const ps = data?.pumps ?? [];
    return { water: ps.reduce((a, p) => a + p.water_m3_p50, 0), req: ps.reduce((a, p) => a + p.requested_m3, 0) };
  }, [data]);

  const suggest = async (pid: string) => {
    setBusy(true);
    setErr(null);
    try {
      const r = await getJSON<Suggest>(`/api/cluster/suggest?pump=${pid}`);
      setSugg(r);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "That did not work. Please try again.");
    } finally {
      setBusy(false);
    }
  };
  const move = async () => {
    if (!pending) return;
    setBusy(true);
    try {
      const r = await postJSON<{ booking_id: string; to_pump: string; slot_start: string | null; slot_end: string | null; expected_today_m3: number; unlock_code: string | null }>(
        "/api/tools/transfer_booking", { args: { booking_id: pending.booking_id, to_pump: pending.to_pump }, confirm: true }, OPERATOR_TOKEN);
      setDone(`Booking ${r.booking_id} is now at ${pumpName(r.to_pump)}${r.slot_start ? `, ${r.slot_start} to ${r.slot_end}` : ""}: about ${fmt.n(r.expected_today_m3)} m³ today${r.unlock_code ? `. The new code is ${r.unlock_code}` : ""}.`);
      setSugg(null);
      reload();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "That did not work. Please try again.");
    } finally {
      setPending(null);
      setBusy(false);
    }
  };

  return (
    <Shell title="Three pumps">
      <ErrorNote error={error || err} />
      <p className="-mt-2 mb-4 flex flex-wrap items-center gap-x-2 gap-y-1 text-[15px] text-fog"><SourceTag kind="simulated" /> The land and the sun are real. The three pumps, their farmers and their day are made up.</p>
      <div className="grid min-w-0 gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <div className="flex min-w-0 flex-col gap-4 max-xl:contents">
          <Panel title="Where they stand" right={
            <div className="flex gap-1" role="group" aria-label="Map layer">
              <Btn tone={layer === "true" ? "sun" : "ghost"} onClick={() => setLayer("true")}>Satellite</Btn>
              <Btn tone={layer === "crops" ? "sun" : "ghost"} onClick={() => setLayer("crops")}>Crop seasons</Btn>
            </div>}>
            <SiteMap pumps={data?.pumps ?? []} village={village} bounds={bounds} layer={layer} classes={crops?.classes ?? []} />
          </Panel>
          {recharge && <div className="max-xl:order-last"><PutBack r={recharge} /></div>}
        </div>

        <div className="flex min-w-0 flex-col gap-4">
          <Panel>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Stat label="Pumps reporting" value={`${data?.transmitting ?? "–"} of ${data?.pumps.length ?? "–"}`} tone={data && data.transmitting < data.pumps.length ? "sun" : "default"} />
              <Stat label="Fields booked today" value={data ? data.pumps.reduce((a, p) => a + p.bookings_today, 0) : "–"} />
              <Stat label="Planned today" value={fmt.n(totals.water)} unit="m³" tone="water" />
              <Stat label="Booked" value={fmt.n(totals.req)} unit="m³" />
            </div>
            {data?.context && <p className="mt-3 text-[14px] text-mist">Why we watch for silence: on one state&apos;s portal only {fmt.pct(data.context.value)} of the pumps that ever reported were still doing so. {data.context.note}</p>}
          </Panel>

          {data?.pumps.map((p) => (
            <Panel key={p.pump_id} title={<span className="flex items-center gap-2"><span className="inline-block h-3 w-3 rounded-full border border-ink/40" style={{ background: PUMP_COLOR[p.pump_id] }} />{oneName(p.name)}</span>}
              right={<Link href={`/passport/${p.pump_id}`} className="py-1 text-[15px] underline underline-offset-4">Pump Passport</Link>}>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="flex flex-col gap-0.5">
                  <div className="text-[14px] text-mist">Is it reporting?</div>
                  <div className={`text-lg ${p.health.alert ? "text-fault" : "text-ink"}`}>{HEALTH[p.health.status]}</div>
                  {data && <Heartbeat h={p.health} clock={data.clock} />}
                  {p.health.status !== "live" && <div className="text-[14px] text-mist">{p.health.reason_en}</div>}
                </div>
                <div className="flex flex-col gap-0.5">
                  <div className="text-[14px] text-mist">Water planned today</div>
                  <div className="num text-lg text-water-ink">{fmt.n(p.water_m3_p50)} <span className="text-[14px] text-mist">of {fmt.n(p.requested_m3)} m³ booked</span></div>
                  <div className="text-[14px] text-mist">{p.bookings_today} booking{p.bookings_today === 1 ? "" : "s"}, {p.plots} plots</div>
                  {p.fault && <div className="text-[14px] text-fault">Stopped: {faultInWords(p.fault) ?? "a fault"} ({p.fault})</div>}
                  {p.full_later.length > 0 && <div className="text-[14px] text-mist">{p.full_later.length} get{p.full_later.length === 1 ? "s" : ""} the rest tomorrow or later, in time for the crop</div>}
                  {p.short_today.length > 0 && <div className="text-[14px] text-sun-ink">{p.short_today.length} will get less than promised</div>}
                  {p.told_no > 0 && <div className="text-[14px] text-mist">{p.told_no} told no this morning, and called when a place becomes free</div>}
                </div>
                <div className="flex flex-col gap-0.5">
                  <div className="text-[14px] text-mist">Salt in the borewell</div>
                  <div className={`num text-lg ${QUAL[p.water_quality.restriction]}`}>{p.water_quality.ec_dsm} <span className="text-[14px] text-mist">dS/m</span></div>
                  <div className="text-[14px] text-mist">{p.water_quality.label_en}</div>
                </div>
              </div>
              {(p.short_today.length > 0 || p.fault) && (
                <div className="mt-3 border-t border-soil pt-3">
                  <Btn tone="sun" onClick={() => suggest(p.pump_id)} disabled={busy}>{busy && sugg === null ? "Asking the neighbours" : "Can a neighbour take it?"}</Btn>
                </div>
              )}
            </Panel>
          ))}

          {data && !data.pumps.some((p) => p.short_today.length > 0 || p.fault) && (
            <p className="rounded-[16px] border border-soil bg-night-2 px-5 py-4 text-[15px] text-fog">Nothing has to move now. When a pump stops or will miss a promise, a button here asks the other two.</p>
          )}

          {sugg && (
            <Panel title={`What a neighbour could take from ${pumpName(sugg.pump_id)}`} right={c?.transfer_max_channel_m && <span className="text-[14px] text-mist">not more than {c.transfer_max_channel_m.value} m away</span>}>
              {sugg.suggestions.length === 0 ? <p className="text-[15px] text-fog">No pump within reach has sun to spare for them today.</p> : (
                <ul className="flex flex-col gap-2">
                  {sugg.suggestions.map((s) => (
                    <li key={s.booking_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-night px-3 py-2 text-[15px]">
                      <span>Booking <span className="num">{s.booking_id}</span> needs {fmt.n(s.need_m3)} m³ and gets about {fmt.n(s.expected_here_m3)} here.</span>
                      <span className="text-water-ink">{pumpName(s.to_pump)}, {fmt.n(s.distance_m)} m away, has about {fmt.n(s.expected_today_m3)} m³{s.slots ? ` at ${s.slots}` : ""}.</span>
                      <Btn tone="sun" onClick={() => setPending(s)}>Move it</Btn>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          )}
          {done && <p role="status" className="rounded-lg border border-leaf/40 bg-leaf/10 px-4 py-3 text-[15px] text-leaf-ink">{done}</p>}
        </div>
      </div>

      {pending && (
        <Ask title={`Move booking ${pending.booking_id} to ${pumpName(pending.to_pump)}?`} onClose={() => setPending(null)}>
          <p className="mt-2 text-[15px] leading-relaxed text-fog">The farmer is told the new time and gets a new unlock code. The code for the old pump stops working.</p>
          <div className="mt-4 flex justify-end gap-2">
            <Btn onClick={() => setPending(null)}>Keep it here</Btn>
            <Btn tone="sun" onClick={move} disabled={busy}>Move it</Btn>
          </div>
        </Ask>
      )}
    </Shell>
  );
}

function PutBack({ r }: { r: Recharge }) {
  const [from, to] = r.period.split(" to ");
  return (
    <Panel title="Putting the water back">
      <p className="text-[15px] text-fog">The three pumps took <span className="num text-ink">{fmt.n(r.extraction_m3_per_year)} m³</span> out of the ground{to ? ` from ${shortDate(from)} to ${shortDate(to)}` : " in a year"}, by their receipts. This would bring as much rain back into it:</p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        {r.options.map((o) => (
          <div key={o.kind} className={`rounded-lg border p-3 ${r.cheapest === o.kind ? "border-water" : "border-soil"}`}>
            <div className="text-[15px] font-semibold">{o.name_en.replaceAll(" x ", " × ")}</div>
            <div className="num mt-1 text-2xl text-water-ink">{o.count} <span className="text-[14px] text-mist">× {fmt.n(o.m3_per_year_each)} m³ a year</span></div>
            <div className="num text-[14px] text-mist">{fmt.rs(o.total_cost_rs)} to build, {fmt.rs(o.rs_per_m3_year, 0)} for each m³ a year</div>
            <div className="text-[14px] text-mist">{r.cheapest === o.kind ? "The cheaper one. " : ""}{o.source_kind.startsWith("published") ? "Figure from a published plan for Rajasthan; Bihar needs its own before anybody pays for one." : "Our own estimate."}</div>
          </div>
        ))}
      </div>
    </Panel>
  );
}
