"use client";

import { useCallback, useSyncExternalStore } from "react";

/** Whether a media query holds now. False while the page is drawn on the server. */
export function useMedia(query: string): boolean {
  const watch = useCallback((cb: () => void) => {
    const m = window.matchMedia(query);
    m.addEventListener("change", cb);
    return () => m.removeEventListener("change", cb);
  }, [query]);
  return useSyncExternalStore(watch, () => window.matchMedia(query).matches, () => false);
}

export const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Scrolls until everything from `first` to `last` stands between the header and the tour bar. If both do not fit, `last` does. */
export function bringIntoView(first: Element, last: Element) {
  const gap = 8;
  const top = (document.querySelector("header")?.getBoundingClientRect().bottom ?? 0) + gap;
  const bottom = Math.min(document.querySelector("[data-tour]")?.getBoundingClientRect().top ?? Infinity, window.innerHeight) - gap;
  const from = first.getBoundingClientRect().top - top, to = last.getBoundingClientRect().bottom - bottom;
  const by = to > 0 ? to : from < 0 ? Math.max(from, to) : 0;
  if (Math.abs(by) > 1) window.scrollBy({ top: by, behavior: calm() ? "auto" : "smooth" });
}
