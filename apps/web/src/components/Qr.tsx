"use client";

import { useMemo } from "react";
import { encode } from "uqr";

/** A QR code drawn as one SVG path, dark on light with a quiet zone, so any phone camera reads it. */
export function Qr({ text, size = 200, label }: { text: string; size?: number; label: string }) {
  const { d, n } = useMemo(() => {
    const q = encode(text, { ecc: "M", border: 3 });
    const cells: string[] = [];
    q.data.forEach((row, y) => row.forEach((on, x) => on && cells.push(`M${x} ${y}h1v1h-1z`)));
    return { d: cells.join(""), n: q.size };
  }, [text]);
  return (
    <svg role="img" aria-label={label} width={size} height={size} viewBox={`0 0 ${n} ${n}`} shapeRendering="crispEdges" className="rounded-[10px] bg-white">
      <path d={d} fill="#2b2a1b" />
    </svg>
  );
}
