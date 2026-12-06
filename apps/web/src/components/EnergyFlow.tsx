"use client";

import { SunFace } from "@/components/Art";

/**
 * Energy flow as wired: sun -> DC bus. The bus feeds the Altivar Solar drive, whose output goes through
 * interlocked contactors to the pump (K1) or the flour mill / chaff cutter (K2 / K3), one at a time; and,
 * separately, a DC charger that fills battery packs with sun the drive leaves unused.
 * Dash speed is proportional to the power on each path; idle paths are drawn faint and still.
 */
export function EnergyFlow({
  pvKw,
  pumpKw,
  flowM3h,
  activeLoad,
  loadKw,
  batteryKw,
  driveState,
  fault,
}: {
  pvKw: number;
  pumpKw: number;
  flowM3h: number;
  activeLoad: "mill" | "chaff" | null;
  loadKw: number;
  batteryKw: number;
  driveState: string;
  fault: string | null;
}) {
  const dur = (kw: number) => (kw > 0.05 ? `${Math.max(0.35, 2.4 - kw * 0.45)}s` : "0s");
  const path = (d: string, kw: number, color: string) => (
    <g>
      <path d={d} fill="none" stroke="var(--soil)" strokeWidth="7" strokeLinecap="round" />
      <path
        d={d}
        fill="none"
        stroke={kw > 0.05 ? color : "transparent"}
        strokeWidth="3"
        strokeLinecap="round"
        className={kw > 0.05 ? "flow-line" : ""}
        style={{ ["--flow-dur" as string]: dur(kw) }}
      />
    </g>
  );
  const node = (x: number, y: number, label: string, value: string, color: string, sub?: string) => (
    <g transform={`translate(${x - 20},${y})`}>
      <rect x="-80" y="-34" width="160" height="68" rx="10" fill="var(--night-2)" stroke={color} strokeOpacity="0.7" />
      <text x="0" y="-10" textAnchor="middle" fontSize="15" fill="var(--mist)">
        {label}
      </text>
      <text x="0" y="18" textAnchor="middle" fontSize="21" fill="var(--ink)" className="num">
        {value}
      </text>
      {sub && (
        <text x="90" y="5" textAnchor="start" fontSize="15" fill="var(--mist)" className="num">
          {sub}
        </text>
      )}
    </g>
  );
  return (
    <svg viewBox="0 0 820 330" className="block h-auto w-full" role="img"
      aria-label={`Energy flow: ${pvKw.toFixed(2)} kW solar on the DC bus; through the drive ${pumpKw.toFixed(2)} kW to the pump and ${loadKw.toFixed(2)} kW to ${activeLoad ?? "no machine"}; ${batteryKw.toFixed(2)} kW through the DC charger to batteries`}>
      {/* sun */}
      <g transform="translate(90,165)">
        <circle r="44" fill="var(--sun)" opacity={0.18 + Math.min(pvKw / 5, 1) * 0.6} />
        <SunFace r={22} />
        <text y="74" textAnchor="middle" fontSize="15" fill="var(--mist)">Solar array 5 kWp</text>
        <text y="98" textAnchor="middle" fontSize="21" fill="var(--ink)" className="num">{pvKw.toFixed(2)} kW</text>
      </g>
      {path("M 136 165 L 196 165", pvKw, "var(--sun)")}
      {path("M 204 165 L 264 165", pumpKw + loadKw, "var(--sun)")}
      {path("M 200 169 L 200 290 L 264 290", batteryKw, "var(--se)")}
      <circle cx="200" cy="165" r="5" fill="var(--ink)" />
      <text x="200" y="150" textAnchor="middle" fontSize="12" fill="var(--mist)">DC bus</text>
      {/* DC charger: batteries never sit on the drive's AC output */}
      <g transform="translate(330,290)">
        <rect x="-66" y="-26" width="132" height="52" rx="8" fill="var(--night-3)" stroke="var(--se)" strokeOpacity="0.7" />
        <text y="-4" textAnchor="middle" fontSize="14" fill="var(--ink)">DC charger</text>
        <text y="15" textAnchor="middle" fontSize="12" fill="var(--mist)">spare sun only</text>
      </g>
      {/* drive */}
      <g transform="translate(330,165)">
        <rect x="-66" y="-52" width="132" height="104" rx="8" fill="var(--night-3)" stroke={fault ? "var(--fault)" : "var(--se)"} strokeWidth="2" />
        <text y="-28" textAnchor="middle" fontSize="13" fill="var(--se-ink)">Schneider</text>
        <text y="-8" textAnchor="middle" fontSize="15" fill="var(--ink)">Altivar Solar</text>
        <text y="16" textAnchor="middle" fontSize="13" fill={fault ? "var(--fault)" : "var(--mist)"}>
          {fault ? `FAULT ${fault}` : driveState.replaceAll("_", " ")}
        </text>
        <text y="38" textAnchor="middle" fontSize="12" fill="var(--mist)">simulated drive</text>
      </g>
      {path("M 396 140 C 470 140 470 60 510 60", pumpKw, "var(--water)")}
      {path("M 396 165 C 470 165 470 165 510 165", loadKw, "var(--sun)")}
      {path("M 396 290 L 510 290", batteryKw, "var(--se)")}
      <text x="452" y="88" textAnchor="middle" fontSize="12" fill={pumpKw > 0.05 ? "var(--ink)" : "var(--mist)"}>K1</text>
      <text x="452" y="156" textAnchor="middle" fontSize="12" fill={loadKw > 0.05 ? "var(--ink)" : "var(--mist)"}>{activeLoad === "chaff" ? "K3" : "K2"}</text>
      {node(610, 60, "Pump: water", `${flowM3h.toFixed(1)} m³/h`, "var(--water)", `${pumpKw.toFixed(1)} kW in`)}
      {node(610, 165, activeLoad === "chaff" ? "Chaff cutter" : "Flour mill", `${loadKw.toFixed(2)} kW`, "var(--sun)", activeLoad ? "on" : "idle")}
      {node(610, 290, "Battery packs", `${batteryKw.toFixed(2)} kW`, "var(--se)")}
    </svg>
  );
}
