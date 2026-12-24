import { useEffect } from "react";

const MOVES = ["wheel", "touchstart", "pointerdown", "keydown"] as const;

/** Keeps `id` where the link put it while the data above it is still arriving, until the reader moves or five seconds have passed. */
function hold(id: string): () => void {
  const grown = new ResizeObserver(() => document.getElementById(id)?.scrollIntoView());
  const stop = () => {
    grown.disconnect();
    clearTimeout(timer);
    for (const m of MOVES) window.removeEventListener(m, stop);
  };
  const timer = setTimeout(stop, 5000);
  for (const m of MOVES) window.addEventListener(m, stop, { passive: true });
  grown.observe(document.body);
  return stop;
}

/** A link into a page, such as /judge#questions, lands on its target and stays there. */
export function useHoldTarget(path: string) {
  useEffect(() => {
    let stop: (() => void) | undefined;
    const start = () => {
      stop?.();
      const id = location.hash.slice(1);
      stop = id && id !== "main" ? hold(id) : undefined;
    };
    start();
    window.addEventListener("hashchange", start);
    return () => {
      stop?.();
      window.removeEventListener("hashchange", start);
    };
  }, [path]);
}
