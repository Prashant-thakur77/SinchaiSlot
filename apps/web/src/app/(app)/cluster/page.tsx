"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Shell } from "@/components/Shell";
import { Ask } from "@/components/Ask";
import { Btn, ErrorNote, Panel, SourceTag, Stat } from "@/components/ui";
import { fmt, getJSON, OPERATOR_TOKEN, postJSON, useApi } from "@/lib/api";

type Health = { pump_id: string; status: "live" | "late" | "silent" | "stalled" | "never"; last_seen: string | null; minutes_since: number | null; reason_en: string; reason_hi: string; alert: boolean; source: string };
type Quality = { borewell: string; ec_dsm: number; tds_mg_l: number; restriction: "none" | "slight_moderate" | "severe"; label_en: string; label_hi: string; crops_ok: string[]; crops_at_risk: string[]; source: string };
type Pump = { pump_id: string; name: string; kwp: number; lon: number; lat: number; operator: string; plots: number; bookings_today: number; water_m3_p50: number; requested_m3: number; short_today: { booking_id: string; need_m3: number; expected_today_m3: number }[]; full_later: { booking_id: string; left_m3: number; expected_today_m3: number; full_by: string }[]; told_no: number; fault: string | null; live: boolean; health: Health; water_quality: Quality };
type Cluster = { day: string; clock: string; pumps: Pump[]; transmitting: number; context: { value: number; note: string } };
type Suggest = { pump_id: string; fault: string | null; suggestions: { booking_id: string; need_m3: number; expected_here_m3: number; to_pump: string; distance_m: number; expected_today_m3: number; slots: string | null }[] };
type Recharge = { extraction_m3_per_year: number; target_m3_per_year: number; period: string; cheapest: string | null; options: { kind: string; name_en: string; name_hi: string; m3_per_year_each: number; cost_rs_each: number; count: number; total_m3_per_year: number; total_cost_rs: number; rs_per_m3_year: number; source_kind: string }[] };
type Village = { plots: { features: { geometry: { coordinates: number[][][] }; properties: { plot_id: string; pump_id: string; crop: string; booking: string | null } }[] } };
type Bounds = { west: number; south: number; east: number; north: number };

const HEALTH: Record<Health["status"], { cls: string; en: string; hi: string }> = {
  live: { cls: "bg-leaf", en: "Reporting", hi: "डेटा आ रहा है" },
  late: { cls: "bg-sun", en: "Late", hi: "देर से" },
  silent: { cls: "bg-fault", en: "Silent", hi: "बंद" },
  stalled: { cls: "bg-fault", en: "Stalled", hi: "रुका" },
  never: { cls: "bg-mist", en: "Never reported", hi: "कभी नहीं" },
};
const QUAL: Record<Quality["restriction"], string> = { none: "text-leaf-ink", slight_moderate: "text-sun-ink", severe: "text-fault" };
const PUMP_COLOR: Record<string, string> = { P1: "#F2B33D", P2: "#5FB3E6", P3: "#9BC46A" };

/** Heartbeat of a pump's telemetry: a pulse every half hour it reported today, flat once it went quiet. Drawn
 *  from the health monitor's last-seen time; not a raw signal. */
function Heartbeat({ h, clock }: { h: Health; clock: string }) {
  const toMin = (s: string) => Number(s.slice(0, 2)) * 60 + Number(s.slice(3, 5));
  const now = toMin(clock);
  const last = h.last_seen ? toMin(h.last_seen.slice(11, 16)) : 360;
  const W = 240;
  const x = (m: number) => ((m - 360) / 720) * W;
  let d = "M0 12";
  for (let m = 360; m <= Math.max(360, now); m += 30) {
    const alive = m <= last;
    d += alive ? ` L${x(m) - 4} 12 L${x(m) - 2} 3 L${x(m)} 20 L${x(m) + 2} 12` : ` L${x(m)} 12`;
  }
  const bad = h.status === "silent" || h.status === "stalled" || h.status === "never";
  return (
    <svg viewBox={`0 0 ${W} 24`} className="mt-1 h-6 w-full max-w-[240px]" aria-hidden>
      <path d={d} fill="none" stroke={bad ? "var(--fault)" : "var(--leaf)"} strokeWidth={1.3} strokeLinejoin="round" />
      <circle cx={x(Math.max(360, now))} cy={12} r={2.5} fill={bad ? "var(--fault)" : "var(--leaf)"} />
    </svg>
  );
}

function SiteMap({ pumps, village, bounds, layer }: { pumps: Pump[]; village: Village | null; bounds: Bounds | null; layer: "true" | "crops" }) {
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
      <div className="mt-2 flex flex-wrap items-center gap-2 text-[13px] text-mist">
        <SourceTag kind="real" /> Sentinel-2 L2A, 26 Jan 2025, 10 m
        <SourceTag kind="simulated" /> three made-up pumps on real farmland near Pusa, Samastipur
      </div>
    </div>
  );
}

export default function ClusterPage() {
  const { data, error, reload } = useApi<Cluster>("/api/cluster", 5000);
  const { data: village } = useApi<Village>("/api/village?pump=all");
  const { data: bounds } = useApi<Bounds>("/basemap/samastipur_s2_truecolor.json");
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
      setErr(String(e));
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
      setDone(`${r.booking_id} → ${r.to_pump}, ${r.slot_start ?? "–"}–${r.slot_end ?? "–"}, ~${fmt.n(r.expected_today_m3)} m³ today${r.unlock_code ? `, new code ${r.unlock_code}` : ""}`);
      setSugg(null);
      reload();
    } catch (e) {
      setErr(String(e));
    } finally {
      setPending(null);
      setBusy(false);
    }
  };

  return (
    <Shell title="Three pumps">
      <ErrorNote error={error || err} />
      <div className="grid min-w-0 gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <Panel className="xl:sticky xl:top-4 xl:self-start" title="Where they stand" right={
          <div className="flex gap-1" role="group" aria-label="Map layer">
            <Btn tone={layer === "true" ? "sun" : "ghost"} onClick={() => setLayer("true")}>Satellite</Btn>
            <Btn tone={layer === "crops" ? "sun" : "ghost"} onClick={() => setLayer("crops")}>Crop seasons</Btn>
          </div>}>
          <SiteMap pumps={data?.pumps ?? []} village={village} bounds={bounds} layer={layer} />
          {layer === "crops" && (
            <p className="mt-2 text-[13px] text-mist">From 30 clear satellite pictures, June 2024 to May 2025: 73% of this square carries two crops a year. The colours show seasons, not kinds of crop, and nobody has checked them in the field.</p>
          )}
        </Panel>

        <div className="flex min-w-0 flex-col gap-4">
          <Panel>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Stat label="Pumps reporting" value={`${data?.transmitting ?? "–"}/${data?.pumps.length ?? "–"}`} tone={data && data.transmitting < data.pumps.length ? "sun" : "default"} />
              <Stat label="Planned today" value={fmt.n(totals.water)} unit="m³" tone="water" source="simulated" />
              <Stat label="Asked for" value={fmt.n(totals.req)} unit="m³" />
              <Stat label="Clock" value={data?.clock ?? "–"} sub={data?.day} />
            </div>
            <p className="mt-3 text-[13px] text-mist">Why watch for silence: on one state portal only {fmt.pct(data?.context.value)} of pumps that ever reported were still transmitting ({data?.context.note}).</p>
          </Panel>

          {data?.pumps.map((p) => (
            <Panel key={p.pump_id} title={<span className="flex items-center gap-2"><span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: PUMP_COLOR[p.pump_id] }} />{p.name}</span>}
              right={<Link href={`/passport/${p.pump_id}`} className="text-[13px] text-sun-ink underline-offset-2 hover:underline">Pump Passport →</Link>}>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="flex flex-col gap-1">
                  <div className="flex items-center gap-2 text-[13px] text-mist">Data health</div>
                  <div className="flex items-center gap-2">
                    <span className={`h-2.5 w-2.5 rounded-full ${HEALTH[p.health.status].cls} ${p.health.status === "live" ? "motion-safe:animate-pulse" : ""}`} aria-hidden />
                    <span className={`text-lg ${p.health.alert ? "text-fault" : "text-ink"}`}>{HEALTH[p.health.status].en}</span>
                    <span className="text-[13px] text-mist" lang="hi">{HEALTH[p.health.status].hi}</span>
                  </div>
                  <div className="text-[13px] text-mist">{p.health.reason_en}</div>
                  {data && <Heartbeat h={p.health} clock={data.clock} />}
                  <div className="text-[13px] text-mist">{p.health.source}</div>
                </div>
                <div className="flex flex-col gap-1">
                  <div className="flex items-center gap-2 text-[13px] text-mist">Today <SourceTag kind="simulated" /></div>
                  <div className="num text-lg text-water-ink">{fmt.n(p.water_m3_p50)} <span className="text-[13px] text-mist">of {fmt.n(p.requested_m3)} m³</span></div>
                  <div className="text-[13px] text-mist">{p.bookings_today} booking{p.bookings_today === 1 ? "" : "s"} · {p.plots} plots{p.fault ? <span className="text-fault"> · fault {p.fault}</span> : null}</div>
                  {p.full_later.length > 0 && <div className="text-[13px] text-mist">{p.full_later.length} get{p.full_later.length === 1 ? "s" : ""} the rest tomorrow or later, in time for the crop</div>}
                  {p.short_today.length > 0 && <div className="text-[13px] text-sun-ink">{p.short_today.length} will get less than promised</div>}
                  {p.told_no > 0 && <div className="text-[13px] text-mist">{p.told_no} told no in the morning; called first if a place becomes free</div>}
                </div>
                <div className="flex flex-col gap-1">
                  <div className="flex items-center gap-2 text-[13px] text-mist">Borewell water <SourceTag kind="simulated" /></div>
                  <div className={`num text-lg ${QUAL[p.water_quality.restriction]}`}>{p.water_quality.ec_dsm} <span className="text-[13px] text-mist">dS/m · {p.water_quality.tds_mg_l} mg/l</span></div>
                  <div className="text-[13px] text-mist">{p.water_quality.label_en}</div>
                  <div className="text-[13px] text-mist" lang="hi">{p.water_quality.label_hi}</div>
                </div>
              </div>
              {(p.short_today.length > 0 || p.fault) && (
                <div className="mt-3 border-t border-soil pt-3">
                  <Btn tone="sun" onClick={() => suggest(p.pump_id)} disabled={busy}>{busy && sugg === null ? "Asking the neighbours…" : "Can a neighbour take it?"}</Btn>
                </div>
              )}
            </Panel>
          ))}

          {data && !data.pumps.some((p) => p.short_today.length > 0 || p.fault) && (
            <p className="rounded-[16px] border border-soil bg-night-2 px-5 py-4 text-[15px] text-fog">Nothing has to move now. When a pump stops or will miss a promise, a button here asks the other two.</p>
          )}

          {sugg && (
            <Panel title={`Bookings of ${sugg.pump_id} that a neighbour could take`} right={<span className="text-[13px] text-mist">within 700 m of field channel</span>}>
              {sugg.suggestions.length === 0 ? <p className="text-[13px] text-mist">No pump within reach has sun to spare for them today.</p> : (
                <ul className="flex flex-col gap-2">
                  {sugg.suggestions.map((s) => (
                    <li key={s.booking_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-night px-3 py-2">
                      <span className="num text-[13px]">{s.booking_id} · needs {fmt.n(s.need_m3)} m³ · here ~{fmt.n(s.expected_here_m3)}</span>
                      <span className="num text-[13px] text-water-ink">{s.to_pump} ({fmt.n(s.distance_m)} m): ~{fmt.n(s.expected_today_m3)} m³ {s.slots ?? ""}</span>
                      <Btn tone="sun" onClick={() => setPending(s)}>Move</Btn>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          )}
          {done && <p role="status" className="rounded-lg border border-leaf/40 bg-leaf/10 px-3 py-2 text-[13px] text-leaf-ink">Moved: {done}</p>}

          {recharge && (
            <Panel title="Putting the water back" right={<span className="text-[13px] text-mist">{recharge.period}</span>}>
              <p className="text-[13px] text-mist">The three pumps drew <span className="num text-ink">{fmt.n(recharge.extraction_m3_per_year)} m³</span> of groundwater in the last year (from the receipts). To put it back:</p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {recharge.options.map((o) => (
                  <div key={o.kind} className={`rounded-lg border p-3 ${recharge.cheapest === o.kind ? "border-water/60" : "border-soil"}`}>
                    <div className="flex items-center justify-between gap-2"><span className="text-ink">{o.name_en}</span><SourceTag kind={o.source_kind.startsWith("published") ? "published" : "assumption"} /></div>
                    <div className="text-[13px] text-mist" lang="hi">{o.name_hi}</div>
                    <div className="num mt-2 text-2xl text-water-ink">{o.count} <span className="text-[13px] text-mist">× {fmt.n(o.m3_per_year_each)} m³/yr</span></div>
                    <div className="num text-[13px] text-mist">{fmt.rs(o.total_cost_rs)} · {fmt.rs(o.rs_per_m3_year, 1)} per m³ of yearly recharge</div>
                  </div>
                ))}
              </div>
              <p className="mt-2 text-[13px] text-mist">The shaft figure is a CGWB planning norm from a Rajasthan block plan; confirm a Bihar value before funding.</p>
            </Panel>
          )}
        </div>
      </div>

      {pending && (
        <Ask title={`Move ${pending.booking_id} to ${pending.to_pump}?`} onClose={() => setPending(null)}>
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
