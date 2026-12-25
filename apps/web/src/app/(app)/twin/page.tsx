"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CloudStory } from "@/components/CloudStory";
import { skyAt } from "@/components/DayBar";
import { EnergyFlow } from "@/components/EnergyFlow";
import { OwnPhone } from "@/components/OwnPhone";
import { CropLegend, type PlotFeature, PlotMosaic } from "@/components/PlotMosaic";
import { Shell } from "@/components/Shell";
import { Btn, ErrorNote, Readout, Roll, SourceTag } from "@/components/ui";
import { fmt, getJSON, postJSON, type ServerEvent, useApi, useEvents } from "@/lib/api";
import { cropName, stageName } from "@/lib/crops";
import { CLOUD, longDate, spoken } from "@/lib/day";
import { useNames } from "@/lib/names";
import { min } from "@/lib/plan";
import { bringCloud, firstDay, onward, playDay, runTo, SUNDOWN, usePlaying } from "@/lib/play";
import { TOUR, useTour } from "@/lib/tour";
import type { Snapshot, Telemetry } from "@/lib/types";

type Village = {
  plots: { type: "FeatureCollection"; features: PlotFeature[] };
  pumps: { id: string; lon: number; lat: number }[];
  sellers: { id: string; lon: number; lat: number; kind: string; name: string }[];
};

const LANG: Record<string, string> = { mai: "Maithili", bho: "Bhojpuri", hi: "Hindi", en: "English" };

/** Why Saathi rings, for the log. */
const ABOUT: Record<string, string> = {
  stopped: "to say that the pump has stopped", owed: "to say how much water came and when the rest comes", today: "with the hour for today",
  tomorrow: "to say that the water comes on another day", place: "because a place is free", part: "because a part of the field can still be done", released: "to say that an unpaid time was given on",
};

type Limit = { season: string; season_cap_m3: number; used_m3: number; used_fraction: number };
const SEASON: Record<string, string> = { rabi: "winter", zaid: "summer", kharif: "rains" };

type Feed = { ts: string; kind: string; text: string };

export default function TwinPage() {
  const { data: snap, error, reload: reloadState } = useApi<Snapshot>("/api/state", 1500);
  const { data: village } = useApi<Village>("/api/village", 5000);
  const [telLive, setTel] = useState<Telemetry | null>(null);
  const { data: drive } = useApi<Telemetry & { pv_kw_available: number; extras: { flow_m3h_true: number } }>("/api/drive", 3000);
  const { data: ledger, reload: reloadLedger } = useApi<{ rows: { start: string; m3: number; diesel_l_avoided: number; kind: string }[] }>("/api/ledger?limit=200&kind=water", 4000);
  // A receipt event means the ledger just changed: refetch soon instead of waiting for the next poll,
  // so the counters never lag the feed (one fetch per burst of receipts).
  const ledgerTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const refreshLedger = useCallback(() => {
    if (ledgerTimer.current) return;
    ledgerTimer.current = setTimeout(() => {
      ledgerTimer.current = null;
      reloadLedger();
    }, 250);
  }, [reloadLedger]);
  useEffect(() => () => { if (ledgerTimer.current) clearTimeout(ledgerTimer.current); }, []);
  const clock = snap?.clock;
  const tel: Telemetry | null = useMemo(
    () =>
      // A reading from later than the village's clock belongs to the day before the reset.
      telLive && (!drive || telLive.ts >= drive.ts) && (!clock || min(telLive.ts.slice(11, 16)) <= min(clock) + 15)
        ? telLive
        : drive
          ? { ...drive, pv_kw: drive.pv_kw_available, flow_m3h_true: drive.extras?.flow_m3h_true }
          : null,
    [telLive, drive, clock],
  );
  const { data: limit } = useApi<Limit>("/api/budget", 5000);
  const { data: change } = useApi<{ today: { changeovers: number } }>("/api/drive/changeover", 15000);
  const [feed, setFeed] = useState<Feed[]>([]);
  const { named, owners } = useNames();
  const [selected, setSelected] = useState<PlotFeature | null>(null);

  const onEvent = useCallback((e: ServerEvent) => {
    if (e.kind === "telemetry") setTel(e as unknown as Telemetry);
    const push = (text: string) =>
      setFeed((f) => {
        const ts = String(e.ts).slice(11, 16);
        if (f.some((x) => x.ts === ts && x.text === text)) return f; // history replay and live stream overlap
        return [{ ts, kind: e.kind, text }, ...f].slice(0, 30);
      });
    if (e.kind === "receipt") {
      refreshLedger();
      const r = e as unknown as { m3: number; diesel_l_avoided: number; co2_kg_avoided: number; receipt_id: string; farmer_ref: string };
      push(`Receipt ${r.receipt_id}: ${r.m3.toFixed(1)} m³ to ${r.farmer_ref}${r.diesel_l_avoided ? `, ${r.diesel_l_avoided.toFixed(2)} L of diesel not burned` : ""}`);
    }
    if (e.kind === "plan") {
      const p = e as unknown as { version: number; reason: string; changes: { reason_en: string }[] };
      if (p.version > 1) push(`New plan (${p.reason}): ${p.changes.length === 1 ? "1 change" : `${p.changes.length} changes`}`);
    }
    if (e.kind === "nowcast") push(String((e as unknown as { message: string }).message));
    if (e.kind === "callback") {
      const c = e as unknown as { name: string; language: string; change?: { kind?: string } };
      push(`Saathi calls ${c.name} in ${LANG[c.language] ?? "Hindi"} ${ABOUT[c.change?.kind ?? ""] ?? "with the new time"}`);
    }
    if (e.kind === "edge") {
      const ev = e as unknown as { type: string; booking_id?: string; fault?: string; setting?: string; needs?: string };
      if (ev.type === "slot_started") push(`Pump started for booking ${ev.booking_id}`);
      if (ev.type === "unlocked") push(`Booking ${ev.booking_id} paid: unlock code accepted by the pump`);
      if (ev.type === "drive_fault") push(`The drive stopped on fault ${ev.fault}`);
      if (ev.type === "drive_not_set_up") push(`The drive is not set up: ${ev.setting} must be ${ev.needs}. Nothing starts until it is`);
      if (ev.type === "changeover_failed") push("A switch did not follow. All motors are off until somebody has looked at it");
      if (ev.type === "stopped") push("Somebody stopped the machine. It stays off until they start it again");
      if (ev.type === "acknowledged") push("The machine may run again: the rest of the day is planned anew");
    }
    if (e.kind === "morning") setFeed([{ ts: "06:00", kind: "morning", text: `The morning of ${longDate((e as unknown as { day: string }).day)}: every open booking goes on` }]);
    if (e.kind === "joined") push(`A phone joined the village as ${(e as unknown as { name: string }).name}`);
  }, [refreshLedger]);
  useEvents(onEvent, ["telemetry", "receipt", "plan", "nowcast", "callback", "edge", "joined", "morning"]);
  useEffect(() => {
    // Replay what already happened today so the feed is not empty when the page opens mid-day.
    getJSON<ServerEvent[]>("/api/events/recent?limit=400")
      .then((evs) => evs.filter((e) => e.kind !== "telemetry").forEach((e) => onEvent(e)))
      .catch(() => {});
  }, [onEvent]);

  const now = useMemo(() => {
    if (!snap) return -1;
    const [h, m] = snap.clock.split(":").map(Number);
    return Math.floor(((h - 6) * 60 + m) / 30);
  }, [snap]);
  const cur = snap?.slots[now];
  const activeFarmerId = useMemo(() => {
    if (!village || !snap?.edge?.run || !cur?.farmer) return null;
    return village.plots.features.find((f) => f.properties.farmer === cur.farmer)?.properties.farmer_id ?? null;
  }, [village, snap, cur]);

  // The card under the map: the field that was tapped, or else the one getting water now.
  const card = selected ?? village?.plots.features.find((f) => f.properties.farmer_id === activeFarmerId && !!f.properties.booking) ?? null;

  const pv = tel?.pv_kw ?? 0;
  const todays = (ledger?.rows ?? []).filter((r) => snap && r.start.startsWith(snap.day));
  const today = {
    m3: todays.reduce((a, r) => a + r.m3, 0),
    diesel: todays.reduce((a, r) => a + r.diesel_l_avoided, 0),
    n: todays.length,
  };
  const loadKw = cur ? (cur.action === "mill" ? cur.mill_kwh * 2 : cur.action === "chaff" ? cur.chaff_kwh * 2 : 0) : 0;
  const batKw = cur ? Math.min(cur.battery_kwh * 2, Math.max(pv - (tel?.power_kw ?? 0) - loadKw, 0)) : 0;
  // Water in the run that is on now: metered, but its receipt is written when the run ends.
  const runM3 = snap?.edge?.run?.m3 ?? 0;
  const ownField = !!activeFarmerId && owners.has(activeFarmerId); // the owner had solar water before, so no diesel is counted for it
  const nowMin = snap ? Number(snap.clock.slice(0, 2)) * 60 + Number(snap.clock.slice(3, 5)) : 360;
  // The plan holds the whole day; only the hours that are still to come are "still planned", the running half hour in part.
  const ahead = snap?.slots.reduce((sum, x) => sum + (x.booking_id ? x.water_m3.P50 * Math.min(1, Math.max(0, (min(x.start) + 30 - nowMin) / 30)) : 0), 0);
  const one = ledger?.rows.find((r) => r.diesel_l_avoided > 0);
  const litresPerM3 = one ? one.diesel_l_avoided / one.m3 : 0;

  // The clock can jump (the cloud button, a click on the day bar): refetch the ledger with it.
  useEffect(() => {
    if (clock) refreshLedger();
  }, [clock, refreshLedger]);

  // "Open the village" opens on a working pump: the morning is played through once, then the clock runs on.
  const playing = usePlaying(clock);
  const [failed, setFailed] = useState<string | null>(null);
  const act = useCallback(async (fn: () => Promise<unknown>) => {
    setFailed(null);
    try {
      await fn();
    } catch (e) {
      setFailed(e instanceof Error ? e.message : "That did not work. Please try again.");
    } finally {
      void reloadState();
    }
  }, [reloadState]);
  const asked = useRef(false);
  const start = useCallback(() => act(async () => {
    await playDay("Playing the morning, from 6 am to 9:45 am…", () => runTo("09:45"));
    await postJSON("/api/demo/autoplay", { on: true, speed: 60 });
  }), [act]);
  const stop = useTour();
  const cloudNext = stop !== null && !!TOUR[stop].cloud; // on the tour the cloud is the thing to press, so its button stands in the page
  const early = snap?.clock === "06:00" && !snap.playing;
  const dark = !!snap && snap.clock >= SUNDOWN; // the sun is down: the calls of the evening are made, and the village can go on
  const rang = (from: string) => (snap?.callbacks ?? []).filter((c) => c.at >= from).length;
  const people = (n: number) => (n === 1 ? "one farmer" : `${n} farmers`);
  const nightfall = rang(SUNDOWN) ? `The sun is down. Saathi has rung ${people(rang(SUNDOWN))} whose paid water did not all come.` : "The sun is down, and nobody who paid is still waiting for water.";
  const dawn = firstDay(snap) ? "It is 6 am and the sun is not up yet. Nothing has been pumped."
    : `It is 6 am on day ${snap?.day_no} of ${snap?.of_days}. ${rang("06:00") ? `Saathi has already rung ${people(rang("06:00"))} about their water.` : "Nobody had to be rung."}`;
  useEffect(() => {
    if (!early || asked.current || !new URLSearchParams(window.location.search).has("live")) return;
    asked.current = true;
    const t = setTimeout(() => void start(), 0);
    return () => clearTimeout(t);
  }, [early, start]);

  const running = !!snap?.edge?.run;

  return (
    <Shell title="Today in the village">
      <ErrorNote error={error ?? failed} />
      {(playing || early || dark || (cloudNext && snap)) && (
        <div className={`${playing ? "max-md:hidden" : ""} mb-5 flex min-h-[72px] flex-wrap items-center justify-between gap-3 rounded-[20px] bg-sun/35 px-5 py-3 text-[17px]`}>
          <span role="status">{playing ?? (cloudNext ? (snap?.cloud_applied ? "The cloud has come. The button plays it once more." : `A cloud is on its way: it comes at ${spoken(CLOUD.at)}.`) : dark ? nightfall : dawn)}</span>
          {!playing && (cloudNext
            ? <button data-aim="cloud" onClick={() => act(() => bringCloud(snap))} className="min-h-12 rounded-full bg-ink px-6 text-[17px] font-medium text-paper">Go to the cloud</button>
            : !dark ? <Btn tone="sun" onClick={() => void start()}>Start the day</Btn>
              : snap?.next_day ? <Btn tone="sun" onClick={() => act(() => onward(snap))}>Go on to the next morning</Btn>
                : <span className="text-[16px] text-fog">This was the last of the {snap?.of_days} days.</span>)}
        </div>
      )}
      <CloudStory snap={snap} reload={reloadState} />
      <div className="grid min-w-0 gap-x-6 gap-y-5 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        {/* Stage: the command area itself, lit by the hour */}
        <section aria-label="Command area of pump P1" className="relative min-w-0 overflow-hidden rounded-[20px] border border-soil bg-night-2">
          <div className="pointer-events-none absolute inset-0 transition-[background] duration-1000"
            style={{ background: `radial-gradient(70% 60% at ${15 + ((nowMin - 360) / 720) * 70}% 0%, ${skyAt(nowMin, snap?.cloud_applied)}, transparent 70%)` }} aria-hidden />
          <div className="relative flex flex-wrap items-start justify-between gap-3 px-5 pt-4">
            <div>
              <div className="flex items-center gap-2 text-[14px] text-mist">The fields around pump P1 <SourceTag kind="simulated" /></div>
              <div className="mt-1 h-lead">
                {running && cur?.farmer ? <>Water is going to <span className="text-water-ink">{cur.farmer}</span>{snap?.edge?.run && <span className="num text-mist">, {snap.edge.run.m3.toFixed(0)} m³ so far</span>}</> : cur?.action === "mill" ? <>The sun is turning the <span className="text-sun-ink">flour mill</span></> : cur?.action === "battery" ? <>Leftover sun is <span className="text-sun-ink">charging battery packs</span></> : <>{village ? `${village.plots.features.length} fields, one pump` : "Loading the village…"}</>}
              </div>
            </div>
          </div>
          <div className="relative grid min-w-0 gap-4 px-3 pb-5 md:px-5">
            <div className="relative mx-auto mt-2 w-full max-w-[540px]">
              {village ? (
                <PlotMosaic features={village.plots.features} pump={village.pumps[0]} sellers={village.sellers} activeFarmer={activeFarmerId}
                  selected={selected?.properties.plot_id} onSelect={setSelected} cloud={!!snap?.cloud_applied && snap.clock >= CLOUD.at && snap.clock < CLOUD.over} />
              ) : (
                <div className="grid aspect-square place-items-center rounded bg-night-3 text-[15px] text-mist motion-safe:animate-pulse">The map is on its way.</div>
              )}
            </div>
            <CropLegend features={village?.plots.features ?? []} />
            <div className="min-h-[104px] text-[15px]" aria-live="polite">
              {card ? (
                <div className="rounded-xl border border-ink/10 bg-paper px-4 py-3 text-ink">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                    <b className="text-[17px] font-semibold">{card.properties.farmer}</b>
                    <span className="text-[14px] text-ink/70">{card.properties.tenant ? "Tenant" : card.properties.owner ? "Pump owner" : "Landholder"}, speaks {LANG[card.properties.language] ?? card.properties.language}</span>
                  </div>
                  <dl className="num mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-[14px] sm:grid-cols-4">
                    {[
                      ["Crop", `${cropName(card.properties.crop)}, ${stageName(card.properties.stage)}`],
                      ["Field", `${card.properties.area_ha.toFixed(2)} ha`],
                      ["Water it needs", `${card.properties.need_m3.toFixed(0)} m³`],
                      ["Today", card.properties.slot ?? card.properties.booking ?? "not booked"],
                    ].map(([k, v]) => <div key={k}><dt className="text-ink/60">{k}</dt><dd>{v}</dd></div>)}
                  </dl>
                </div>
              ) : (
                <p className="text-mist">Tap a field to see who farms it, the crop and the water it needs.</p>
              )}
            </div>
          </div>
        </section>

        {/* Energy: where the sun is going right now */}
        <section aria-label="Energy now" className="flex min-w-0 flex-col rounded-[20px] border border-soil bg-night-2 p-4">
          <div className="flex items-baseline justify-between gap-2">
            <h2 className="text-[18px] font-semibold text-ink">Where the sun is going</h2>
            <span className="num text-[14px] text-mist">read from the drive</span>
          </div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-[44px] leading-none text-sun-ink md:text-[56px]">{tel ? <Roll value={pv.toFixed(2)} /> : "–"}</span>
            <span className="text-sm text-mist">{tel ? "kW of sun" : error ? "no reading from the drive" : "loading the reading"}</span>
          </div>
          <div className="my-auto py-4">
            <EnergyFlow pvKw={pv} pumpKw={tel?.power_kw ?? 0} flowM3h={tel?.flow_m3h_true ?? 0}
              activeLoad={cur?.action === "mill" ? "mill" : cur?.action === "chaff" ? "chaff" : null}
              loadKw={loadKw} batteryKw={batKw} driveState={tel?.state ?? "no reading"} fault={tel?.fault ?? null} />
          </div>
          <p className="text-[14px] text-mist">
            One machine on the drive at a time{change ? <>; today&apos;s plan switches it <span className="num text-ink">{change.today.changeovers}</span> times</> : null}.{" "}
            <Link href="/drive#changeover" className="text-fog underline underline-offset-4">How the switch is made</Link>
          </p>
        </section>

        {/* Instrument strip */}
        <section aria-label="Today in numbers" className="grid min-w-0 grid-cols-2 divide-soil border-y border-soil sm:grid-cols-3 sm:divide-x lg:grid-cols-4 xl:col-span-2">
          <Readout label="Water given today" value={ledger ? fmt.n(today.m3 + runM3, 0) : "–"} unit="m³" tone="text-water-ink" sub={!ledger ? "receipts not loaded" : runM3 > 0 ? `${fmt.n(today.m3, 0)} m³ on receipts, ${fmt.n(runM3, 0)} m³ in this run` : `${today.n} receipt${today.n === 1 ? "" : "s"}`} />
          <Readout label="Still planned today" value={fmt.n(ahead, 0)} unit="m³" sub="from now on, if the sun is as forecast" />
          <Readout label="Diesel not burned today" value={ledger ? fmt.n(today.diesel + (ownField ? 0 : runM3 * litresPerM3), 1) : "–"} unit="L" sub="against a 5 HP diesel pump" />
          <div className="col-span-2 min-w-0 px-4 py-3 max-sm:px-0 sm:col-span-1">
            <div className="flex items-center gap-2 text-[14px] text-mist">Groundwater limit{limit?.season ? `, ${SEASON[limit.season] ?? limit.season}` : ""}</div>
            <div className="num mt-1.5 text-[28px] leading-none md:text-[34px]">{limit ? <Roll value={fmt.pct(limit.used_fraction, 0)} /> : "–"}<span className="ml-1.5 text-sm text-mist">used</span></div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-night-3" role="meter" aria-valuemin={0} aria-valuemax={limit?.season_cap_m3 ?? 1} aria-valuenow={limit?.used_m3 ?? 0} aria-label="Groundwater used this season">
              <div className="h-full rounded-full bg-water transition-[width] duration-500" style={{ width: `${Math.min(100, (limit?.used_fraction ?? 0) * 100)}%` }} />
            </div>
            <div className="num mt-1 text-[14px] text-mist">{limit ? `${fmt.n(limit.used_m3, 0)} of ${fmt.n(limit.season_cap_m3, 0)} m³; the pump stops there` : "not loaded"}</div>
          </div>
        </section>

        <OwnPhone scene className="min-w-0 rounded-[20px] border border-soil bg-night-2 p-5 md:p-7 xl:col-span-2" />

        {/* Log */}
        <details className="min-w-0 xl:col-span-2">
          <summary className="cursor-pointer py-1 text-[18px] font-semibold">What happened today <span className="text-[14px] text-mist">({feed.length})</span></summary>
          <ol className="num flex mt-2 max-h-64 flex-col overflow-y-auto border-l border-soil text-[14px]" aria-live="polite" tabIndex={0}>
            {feed.length === 0 && <li className="pl-4 text-mist">{snap ? "The day has not started yet." : "Not loaded."}</li>}
            {feed.map((f, i) => (
              <li key={i} className="relative flex gap-3 py-1 pl-4">
                <span className={`absolute -left-[4px] top-[9px] h-[7px] w-[7px] rounded-full ${f.kind === "nowcast" || f.kind === "callback" ? "bg-water" : f.kind === "receipt" ? "bg-sun" : f.text.startsWith("The drive stopped") ? "bg-fault" : "bg-soil"}`} aria-hidden />
                <span className="shrink-0 text-mist">{f.ts}</span>
                <span className={f.kind === "nowcast" ? "text-water-ink" : "text-fog"}>{named(f.text)}</span>
              </li>
            ))}
          </ol>
        </details>
      </div>
    </Shell>
  );
}
