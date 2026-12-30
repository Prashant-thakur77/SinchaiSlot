"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { villageCode } from "@/lib/village";

export const API = process.env.NEXT_PUBLIC_API_BASE ?? "";

/** What the visitor should know about the connection: all well, showing saved answers, or no answer at all. */
export type Net = "ok" | "saved" | "down";
let net: Net = "ok";
const watchers = new Set<() => void>();
function setNet(n: Net) {
  if (n === net) return;
  net = n;
  watchers.forEach((w) => w());
}
const watch = (w: () => void) => {
  watchers.add(w);
  return () => void watchers.delete(w);
};
export const useNet = () => useSyncExternalStore(watch, () => net, () => "ok" as Net);

/** An answer that did not come, or a "no" from the server, always with a sentence a visitor can read. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function call(path: string, init: RequestInit, waitMs: number): Promise<Response> {
  let r: Response;
  try {
    r = await fetch(`${API}${path}`, { ...init, headers: { ...init.headers, "X-Village": villageCode() }, signal: AbortSignal.timeout(waitMs) });
  } catch {
    throw new ApiError("The server is not answering. Please try again in a moment.", 0);
  }
  if (r.ok) return r;
  let detail: unknown = null;
  try {
    detail = (await r.json()).detail;
  } catch {}
  throw new ApiError(typeof detail === "string" ? detail : r.status >= 500 ? "The server is busy. Please try again in a moment." : "That did not work. Please try again.", r.status);
}

const gone = (e: unknown) => !(e instanceof ApiError) || e.status === 0 || e.status >= 500;

/** Answers saved when the site was built (see `make saved`), shown with a notice while the server cannot be reached. */
const SAVED: Record<string, string> = {
  "/api/numbers": "numbers", "/api/proof": "proof", "/api/constants": "constants", "/api/state": "state", "/api/story": "story", "/api/village": "village",
  "/api/village?pump=all": "village-all", "/api/scale": "scale", "/api/budget": "budget", "/api/bookings": "bookings", "/api/channels/callbacks": "callbacks",
  "/api/issues": "issues", "/api/issues?owner=1": "issues-owner", "/api/events/recent?limit=400": "events",
  "/api/drive": "drive", "/api/drive/calibration": "calibration", "/api/drive/changeover": "changeover", "/api/drive/faults": "faults", "/api/doctor": "doctor",
  "/api/firmware": "firmware", "/api/design": "design", "/api/retrofit": "retrofit", "/api/pilot": "pilot", "/api/evals": "evals", "/api/cluster": "cluster",
  "/api/cluster/recharge": "recharge", "/api/pumps/P1/passport": "passport-P1", "/api/pumps/P2/passport": "passport-P2", "/api/pumps/P3/passport": "passport-P3",
};
const savedName = (path: string) =>
  path.startsWith("/api/ledger?") ? `ledger-${new URLSearchParams(path.split("?")[1]).get("kind") ?? "all"}` : path.startsWith("/api/traces?") ? "traces" : SAVED[path];

async function saved<T>(path: string): Promise<T | null> {
  const name = savedName(path);
  if (!name) return null;
  try {
    const r = await fetch(`/saved/${name}.json`);
    return r.ok ? ((await r.json()) as T) : null;
  } catch {
    return null;
  }
}

const SLOW_MS = 4500; // a little longer than the operator app's own copy waits (sw.js), which is the newer one

/** `early` gets the saved answer when the server lets us wait; the real one still comes, up to 20 seconds after the question. */
export async function getJSON<T>(path: string, early?: (d: T) => void): Promise<T> {
  let answered = false;
  const slow = early && setTimeout(async () => {
    const d = await saved<T>(path);
    if (d === null || answered) return;
    setNet("saved");
    early(d);
  }, SLOW_MS);
  try {
    const r = await call(path, { cache: "no-store" }, 20_000);
    const d = (await r.json()) as T;
    setNet(r.headers.get("X-Saved") ? "saved" : "ok"); // the operator app keeps its last answers on the phone
    return d;
  } catch (e) {
    if (!gone(e)) throw e;
    const d = await saved<T>(path);
    if (d !== null) {
      setNet("saved");
      return d;
    }
    if (net === "ok") setNet("down");
    throw e;
  } finally {
    answered = true;
    clearTimeout(slow);
  }
}

export async function postJSON<T>(path: string, body: unknown = {}, token?: string): Promise<T> {
  const headers = { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) };
  return (await call(path, { method: "POST", headers, body: JSON.stringify(body) }, 60_000)).json() as Promise<T>;
}

/** A sound from the server, such as one line of Saathi's on a call. */
export const getSound = async (path: string): Promise<ArrayBuffer> => (await call(path, {}, 30_000)).arrayBuffer();

/** Whether the server itself answers now, without the saved copies. The notice on every page follows. */
export async function answers(): Promise<boolean> {
  try {
    await call("/api/state", { cache: "no-store" }, 8000);
    setNet("ok");
    return true;
  } catch {
    return false;
  }
}

/** Fetch a JSON resource, optionally re-fetching on an interval. */
export function useApi<T>(path: string | null, refreshMs = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const asking = useRef(false);
  const reload = useCallback(async () => {
    if (!path || asking.current) return; // a slow server is asked once at a time
    asking.current = true;
    try {
      const d = await getJSON<T>(path, (old) => {
        setData((now) => now ?? old); // what is on the screen already is newer
        setLoading(false);
      });
      setData(d);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      asking.current = false;
      setLoading(false);
    }
  }, [path]);
  useEffect(() => {
    const first = setTimeout(reload, 0);
    const t = refreshMs ? setInterval(reload, refreshMs) : undefined;
    return () => {
      clearTimeout(first);
      if (t) clearInterval(t);
    };
  }, [reload, refreshMs]);
  return { data, error, loading, reload, setData };
}

export type ServerEvent = { kind: string; ts: string; [k: string]: unknown };

/** Subscribe to the platform's server-sent events (plan, telemetry, receipt, callback, nowcast, edge). */
export function useEvents(onEvent: (e: ServerEvent) => void, kinds: string[]) {
  const cb = useRef(onEvent);
  useEffect(() => {
    cb.current = onEvent;
  }, [onEvent]);
  const key = kinds.join(",");
  useEffect(() => {
    let es: EventSource | null = null;
    let closed = false;
    let waitMs = 2000;
    const open = () => {
      es = new EventSource(`${API}/api/events?village=${villageCode()}`);
      for (const k of key.split(",")) {
        es.addEventListener(k, (m) => {
          try {
            cb.current({ ...(JSON.parse((m as MessageEvent).data) as object), kind: k } as ServerEvent); // a receipt has a "kind" of its own
          } catch {}
        });
      }
      es.onopen = () => {
        waitMs = 2000;
      };
      es.onerror = () => {
        es?.close();
        if (!closed) setTimeout(() => !closed && open(), waitMs);
        waitMs = Math.min(waitMs * 2, 30_000);
      };
    };
    open();
    return () => {
      closed = true;
      es?.close();
    };
  }, [key]);
}

// Public on purpose: the hosted demo holds simulated data only and visitors act as the operator.
export const OPERATOR_TOKEN = process.env.NEXT_PUBLIC_DEMO_OPERATOR_TOKEN ?? "dev-operator-token";

export const fmt = {
  n: (x: number | null | undefined, d = 0) =>
    x === null || x === undefined || Number.isNaN(x) ? "–" : x.toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: d }),
  pct: (x: number | null | undefined, d = 0) => (x === null || x === undefined ? "–" : `${(x * 100).toFixed(d)}%`),
  signedPct: (x: number | null | undefined, d = 0) =>
    x === null || x === undefined ? "–" : `${x >= 0 ? "+" : "−"}${Math.abs(x * 100).toFixed(d)}%`,
  rs: (x: number | null | undefined, d = 0) => (x === null || x === undefined ? "–" : `₹${fmt.n(x, d)}`),
};

/** One entry of reports/numbers.json: the canonical value, its sentence and where it came from. */
export type CanonNumber = { label: string; value: number | number[]; unit: string; text: string; source: string; how: string; baseline?: number; baseline_text?: string; range_text?: string; two_text?: string; notebook_text?: string; beside?: number[]; better_in?: string; rows?: unknown[] };
type Cell = { value: number | null; text: string };
/** One row of the comparison: the same pump for its owner's land only (A), sold by the hour (B) and on SinchaiSlot (D). */
export type CompareRow = { label: string; note: string; A: Cell; B: Cell; D: Cell };
/** The three ways of selling with the same pump, mill and cutter, so only the way of selling differs. */
export type SameWay = "B+loads" | "C+loads" | "N" | "D";
export type SameRow = { label: string; note: string } & Record<SameWay, Cell>;
export type Canon = { proof_generated_at: string; ways: Record<"A" | "B" | "D", string>; compare: CompareRow[]; same_machines: { ways: Record<SameWay, string>; rows: SameRow[] }; numbers: Record<string, CanonNumber>; limits: string[] };

/** The canonical numbers, fetched once. Every price and impact sentence in the app reads from here. */
export function useCanon() {
  const [c, setC] = useState<Canon | null>(null);
  useEffect(() => {
    // The copy built with the page is there at once. The server's own figures go on top of it: while a new version goes up
    // the server can be the older one for some minutes, and must not take a figure away that the page needs.
    let on = true;
    const add = (n: Canon) => on && setC((was) => (was ? { ...was, ...n, numbers: { ...was.numbers, ...n.numbers } } : n));
    fetch("/saved/numbers.json").then((r) => (r.ok ? r.json() : null)).catch(() => null)
      .then((own: Canon | null) => { if (own) add(own); return getJSON<Canon>("/api/numbers"); }).then(add).catch(() => {});
    return () => { on = false; };
  }, []);
  return c;
}
export const useNumbers = () => useCanon()?.numbers ?? null;
