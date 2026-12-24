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
  const node = (x: number, label: string, value: string, sub: string, color: string, on: boolean) => (
    <g transform={`translate(${x},386)`}>
      <rect x="-70" y="-46" width="140" height="92" rx="12" fill="var(--night-2)" stroke={color} strokeWidth={on ? 2.5 : 1.5} strokeOpacity={on ? 1 : 0.6} />
      <text y="-20" textAnchor="middle" className="text-[16px] max-md:text-[19px]" fill="var(--ink)">{label}</text>
      <text y="9" textAnchor="middle" fontSize="23" fill={on ? "var(--ink)" : "var(--mist)"} className="num">{value}</text>
      <text y="32" textAnchor="middle" className="num text-[14px] max-md:text-[17px]" fill="var(--mist)">{sub}</text>
    </g>
  );
  const pumping = pumpKw > 0.05;
  const second = activeLoad === "chaff" ? "Chaff cutter" : "Flour mill";
  return (
    <svg viewBox="0 0 470 440" className="mx-auto block h-auto w-full max-w-[560px]" role="img"
      aria-label={`Energy flow: ${pvKw.toFixed(2)} kW solar on the DC bus; through the drive ${pumpKw.toFixed(2)} kW to the pump and ${loadKw.toFixed(2)} kW to ${activeLoad ?? "no machine"}; ${batteryKw.toFixed(2)} kW through the DC charger to batteries`}>
      {/* sun */}
      <g transform="translate(236,48)">
        <circle r="44" fill="var(--sun)" opacity={0.18 + Math.min(pvKw / 5, 1) * 0.6} />
        <SunFace r={22} />
        <text x="58" y="-2" className="text-[16px] max-md:text-[19px]" fill="var(--ink)">Solar panels</text>
        <text x="58" y="19" className="num text-[14px] max-md:text-[17px]" fill="var(--mist)">5 kWp, {pvKw.toFixed(1)} kW now</text>
      </g>
      {path("M 236 94 L 236 128", pvKw, "var(--sun)")}
      {path("M 236 128 L 156 128 L 156 158", pumpKw + loadKw, "var(--sun)")}
      {path("M 236 128 L 394 128 L 394 158", batteryKw, "var(--sun)")}
      <circle cx="236" cy="128" r="6" fill="var(--ink)" />
      {/* drive */}
      <g transform="translate(156,206)">
        <rect x="-112" y="-46" width="224" height="92" rx="12" fill="var(--night-3)" stroke={fault ? "var(--fault)" : "var(--se)"} strokeWidth="2.5" />
        <text y="-21" textAnchor="middle" className="text-[14px] max-md:text-[17px]" fill="var(--se-ink)">Schneider</text>
        <text y="4" textAnchor="middle" fontSize="20" fill="var(--ink)">Altivar Solar drive</text>
        <text y="29" textAnchor="middle" className="text-[14px] max-md:text-[17px]" fill={fault ? "var(--fault)" : "var(--mist)"}>
          {fault ? `stopped on fault ${fault}` : STATE[driveState] ?? driveState.replaceAll("_", " ")}
        </text>
      </g>
      {/* DC charger: batteries never sit on the drive's AC output */}
      <g transform="translate(394,206)">
        <rect x="-70" y="-46" width="140" height="92" rx="12" fill="var(--night-3)" stroke="var(--mist)" strokeWidth="1.5" />
        <text y="-8" textAnchor="middle" className="text-[16px] max-md:text-[19px]" fill="var(--ink)">DC charger</text>
        <text y="16" textAnchor="middle" className="text-[14px] max-md:text-[17px]" fill="var(--mist)">spare sun only</text>
      </g>
      {path("M 106 254 C 106 296 76 296 76 338", pumpKw, "var(--water)")}
      {path("M 206 254 C 206 296 236 296 236 338", loadKw, "var(--sun)")}
      {path("M 394 254 L 394 338", batteryKw, "var(--sun)")}
      <text x="112" y="304" className="text-[14px] max-md:text-[17px]" fill={pumping ? "var(--ink)" : "var(--mist)"}>K1</text>
      <text x="200" y="304" textAnchor="end" className="text-[14px] max-md:text-[17px]" fill={loadKw > 0.05 ? "var(--ink)" : "var(--mist)"}>{activeLoad === "chaff" ? "K3" : "K2"}</text>
      {node(76, "Water", pumping ? `${flowM3h.toFixed(1)} m³/h` : "off", pumping ? `${pumpKw.toFixed(1)} kW` : "pump resting", "var(--water)", pumping)}
      {node(236, second, loadKw > 0.05 ? `${loadKw.toFixed(1)} kW` : "off", loadKw > 0.05 ? "running" : "waits for water", "var(--sun)", loadKw > 0.05)}
      {node(394, "Battery packs", batteryKw > 0.05 ? `${batteryKw.toFixed(1)} kW` : "off", batteryKw > 0.05 ? "charging" : "no sun to spare", "var(--mist)", batteryKw > 0.05)}
    </svg>
  );
}

const STATE: Record<string, string> = {
  operation_enabled: "running, simulated",
  switched_on: "ready, simulated",
  ready_to_switch_on: "ready, simulated",
  switch_on_disabled: "stopped, simulated",
  fault: "stopped on a fault",
};
