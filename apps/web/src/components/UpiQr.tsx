"use client";

/**
 * Minimal ISO/IEC 18004 Byte-mode QR Code SVG generator (Versions 1-5, ECC Level L, Mask 0).
 * Supports UPI deep-link payloads up to 106 UTF-8 bytes with zero external dependencies.
 */

const SPEC: { ver: number; size: number; dataCw: number; ecCw: number; align: number[] }[] = [
  { ver: 1, size: 21, dataCw: 19, ecCw: 7, align: [] },
  { ver: 2, size: 25, dataCw: 34, ecCw: 10, align: [6, 18] },
  { ver: 3, size: 29, dataCw: 55, ecCw: 15, align: [6, 22] },
  { ver: 4, size: 33, dataCw: 80, ecCw: 20, align: [6, 26] },
  { ver: 5, size: 37, dataCw: 108, ecCw: 26, align: [6, 30] },
];

const EXP = new Uint8Array(512);
const LOG = new Uint8Array(256);
(() => {
  let x = 1;
  for (let i = 0; i < 255; i++) {
    EXP[i] = x;
    LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
})();

function gfMul(a: number, b: number): number {
  return a === 0 || b === 0 ? 0 : EXP[LOG[a] + LOG[b]];
}

function rsEncode(data: number[], ecLen: number): number[] {
  let gen = [1];
  for (let i = 0; i < ecLen; i++) {
    const next = new Array(gen.length + 1).fill(0);
    const root = EXP[i];
    for (let j = 0; j < gen.length; j++) {
      next[j] ^= gen[j];
      next[j + 1] ^= gfMul(gen[j], root);
    }
    gen = next;
  }
  const res = new Array(ecLen).fill(0);
  for (const byte of data) {
    const factor = byte ^ res[0];
    res.shift();
    res.push(0);
    if (factor !== 0) {
      for (let j = 0; j < ecLen; j++) res[j] ^= gfMul(gen[j + 1], factor);
    }
  }
  return res;
}

function formatBits(mask: number): number {
  // ECC level L = 01 (bits 4..3), mask = 000..111 (bits 2..0)
  const data = (0b01 << 3) | mask;
  let rem = data << 10;
  for (let i = 14; i >= 10; i--) {
    if ((rem >> i) & 1) rem ^= 0x537 << (i - 10);
  }
  return ((data << 10) | rem) ^ 0x5412;
}

export function encodeQrMatrix(text: string): boolean[][] {
  const bytes = Array.from(new TextEncoder().encode(text));
  const spec = SPEC.find((s) => bytes.length + 2 <= s.dataCw) ?? SPEC[SPEC.length - 1];
  const n = spec.size;

  // Build data bit stream: mode=0100 (4b), count (8b), payload, terminator (<=4b), byte pad, pad bytes
  const bits: number[] = [];
  const push = (val: number, len: number) => {
    for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1);
  };
  push(0b0100, 4);
  const maxBytes = spec.dataCw - 2;
  const payload = bytes.slice(0, maxBytes);
  push(payload.length, 8);
  for (const b of payload) push(b, 8);
  const totalBits = spec.dataCw * 8;
  push(0, Math.min(4, totalBits - bits.length));
  while (bits.length % 8 !== 0) bits.push(0);
  const padBytes = [0xec, 0x11];
  for (let i = 0; bits.length < totalBits; i++) push(padBytes[i % 2], 8);

  const dataCw: number[] = [];
  for (let i = 0; i < bits.length; i += 8) {
    let b = 0;
    for (let j = 0; j < 8; j++) b = (b << 1) | bits[i + j];
    dataCw.push(b);
  }
  const allCw = [...dataCw, ...rsEncode(dataCw, spec.ecCw)];

  const mod = Array.from({ length: n }, () => new Array<boolean>(n).fill(false));
  const fn = Array.from({ length: n }, () => new Array<boolean>(n).fill(false));
  const setFn = (r: number, c: number, v: boolean) => {
    if (r >= 0 && r < n && c >= 0 && c < n) {
      mod[r][c] = v;
      fn[r][c] = true;
    }
  };

  // Finder patterns + separators
  const drawFinder = (r0: number, c0: number) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const inBox = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
        const on = inBox && (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
        setFn(r0 + dr, c0 + dc, on);
      }
    }
  };
  drawFinder(0, 0);
  drawFinder(0, n - 7);
  drawFinder(n - 7, 0);

  // Alignment patterns
  for (const r0 of spec.align) {
    for (const c0 of spec.align) {
      if (fn[r0]?.[c0]) continue;
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          const on = Math.abs(dr) === 2 || Math.abs(dc) === 2 || (dr === 0 && dc === 0);
          setFn(r0 + dr, c0 + dc, on);
        }
      }
    }
  }

  // Timing patterns & dark module
  for (let i = 8; i < n - 8; i++) {
    if (!fn[6][i]) setFn(6, i, i % 2 === 0);
    if (!fn[i][6]) setFn(i, 6, i % 2 === 0);
  }
  setFn(n - 8, 8, true);

  // Reserve format info cells
  for (let i = 0; i < 9; i++) {
    if (!fn[8][i]) fn[8][i] = true;
    if (!fn[i][8]) fn[i][8] = true;
  }
  for (let i = n - 8; i < n; i++) {
    fn[8][i] = true;
    fn[i][8] = true;
  }

  // Place data bits in zig-zag columns, apply Mask 0 ((r + c) % 2 === 0)
  const stream: number[] = [];
  for (const cw of allCw) {
    for (let i = 7; i >= 0; i--) stream.push((cw >> i) & 1);
  }
  let idx = 0;
  let up = true;
  for (let c = n - 1; c > 0; c -= 2) {
    if (c === 6) c--;
    for (let k = 0; k < n; k++) {
      const r = up ? n - 1 - k : k;
      for (const cc of [c, c - 1]) {
        if (!fn[r][cc]) {
          const bit = idx < stream.length ? stream[idx++] : 0;
          mod[r][cc] = (bit ^ ((r + cc) % 2 === 0 ? 1 : 0)) === 1;
        }
      }
    }
    up = !up;
  }

  // Write format info (mask 0, MSB=14 .. LSB=0)
  const fmt = formatBits(0);
  for (let i = 0; i < 15; i++) {
    const bit = ((fmt >> (14 - i)) & 1) === 1;
    if (i < 6) mod[8][i] = bit;
    else if (i === 6) mod[8][7] = bit;
    else if (i === 7) mod[8][8] = bit;
    else if (i === 8) mod[7][8] = bit;
    else mod[14 - i][8] = bit;

    if (i < 7) mod[n - 1 - i][8] = bit;
    else mod[8][n - 15 + i] = bit;
  }

  return mod;
}

export function UpiQr({ uri, size = 148 }: { uri: string; size?: number }) {
  const m = encodeQrMatrix(uri);
  const n = m.length;
  const pad = 2;
  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${n + pad * 2} ${n + pad * 2}`}
      className="rounded-lg border border-soil bg-white p-1"
      role="img"
      aria-label={`UPI payment QR code for ${uri}`}
    >
      <rect width={n + pad * 2} height={n + pad * 2} fill="#ffffff" />
      {m.map((row, r) =>
        row.map((on, c) =>
          on ? <rect key={`${r}-${c}`} x={c + pad} y={r + pad} width={1} height={1} fill="#111111" /> : null,
        ),
      )}
    </svg>
  );
}
