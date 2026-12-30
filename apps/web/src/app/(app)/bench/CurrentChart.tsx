"use client";

import { useState } from "react";

const W = 600, H = 150, LEFT = 44, BOTTOM = 24, TOP = 10, SPAN = 60;

/** The motor's current over the last minute, as board B measures it. The band is the time in which the motor was told to run. */
export function CurrentChart({ rows, live }: { rows: [number, number, boolean][]; live: boolean }) {
  const [at, setAt] = useState<number | null>(null);
  const top = Math.max(100, Math.ceil(Math.max(0, ...rows.map((r) => r[1])) / 50) * 50);
  const low = Math.min(0, Math.floor(Math.min(0, ...rows.map((r) => r[1])) / 50) * 50); // the current has a sign, and it stays
  const x = (t: number) => LEFT + ((t + SPAN) / SPAN) * (W - LEFT - 6);
  const y = (ma: number) => TOP + ((top - ma) / (top - low)) * (H - TOP - BOTTOM);
  // A silence in the lines is a gap in the drawing, not a straight line.
  const line = rows.map((r, i) => `${i && r[0] - rows[i - 1][0] <= 1.2 ? "L" : "M"}${x(r[0]).toFixed(1)} ${y(r[1]).toFixed(1)}`).join("");
  const bands: [number, number][] = [];
  rows.forEach((r, i) => {
    if (!r[2]) return;
    if (i && rows[i - 1][2]) bands[bands.length - 1][1] = r[0];
    else bands.push([r[0], r[0]]);
  });
  const near = at === null || !rows.length ? null : rows.reduce((a, b) => (Math.abs(b[0] - at) < Math.abs(a[0] - at) ? b : a));
  const peak = Math.max(0, ...rows.map((r) => Math.abs(r[1])));
  return (
    <figure>
      <figcaption className="flex justify-between gap-3 text-[14px] text-mist">
        <span>Current of the motor, mA</span>
        <span className="num">{near ? `${near[1]} mA, ${Math.abs(near[0]).toFixed(0)} s ago` : live ? "last 60 seconds" : "no new lines"}</span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-1 w-full touch-none" role="img" aria-label={`Current of the motor in the last 60 seconds, at most ${peak} milliampere`}
        onPointerMove={(e) => { const b = e.currentTarget.getBoundingClientRect(); setAt(((((e.clientX - b.left) / b.width) * W - LEFT) / (W - LEFT - 6)) * SPAN - SPAN); }}
        onPointerLeave={() => setAt(null)}>
        {bands.map(([a, b]) => <rect key={a} x={x(a)} y={TOP} width={Math.max(x(b) - x(a), 2)} height={H - TOP - BOTTOM} className="fill-water/25" />)}
        {[top, top / 2, 0].map((v) => (
          <g key={v}>
            <line x1={LEFT} x2={W - 6} y1={y(v)} y2={y(v)} className="stroke-soil" strokeWidth={1} />
            <text x={LEFT - 8} y={y(v) + 5} textAnchor="end" className="num fill-mist text-[14px]">{v}</text>
          </g>
        ))}
        {[-60, -30, 0].map((t) => <text key={t} x={x(t)} y={H - 5} textAnchor={t === 0 ? "end" : t === -60 ? "start" : "middle"} className="num fill-mist text-[14px]">{t === 0 ? "now" : `${t} s`}</text>)}
        <path d={line} fill="none" className="stroke-water-deep" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {near && <><line x1={x(near[0])} x2={x(near[0])} y1={TOP} y2={H - BOTTOM} className="stroke-mist" strokeWidth={1} /><circle cx={x(near[0])} cy={y(near[1])} r={4.5} className="fill-water-deep stroke-night-2" strokeWidth={2} /></>}
      </svg>
    </figure>
  );
}
