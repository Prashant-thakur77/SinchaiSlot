"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CloudScene } from "@/components/CloudScene";
import { Btn } from "@/components/ui";
import { postJSON, useApi } from "@/lib/api";
import { AGAIN, CLOUD, plain, spoken } from "@/lib/day";
import { farmerForTheCloud, sayForRamesh } from "@/lib/ramesh";
import { calm } from "@/lib/screen";
import { short } from "@/lib/plan";
import { cloudOf, type Made } from "@/lib/story";
import type { Snapshot } from "@/lib/types";

const SEEN = "cloud-seen";
const seen = () => { try { return sessionStorage.getItem(SEEN); } catch { return "1"; } };
const mark = (v: string | null) => { try { if (v) sessionStorage.setItem(SEEN, v); else sessionStorage.removeItem(SEEN); } catch {} };

/** After the cloud: the scene, one line with the times one farmer was told, and what Saathi said. When nobody had paid it offers the day with a farmer in it. */
export function CloudStory({ snap, reload, picture = true }: { snap: Snapshot | null; reload: () => unknown; picture?: boolean }) {
  const [step, setStep] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [play, setPlay] = useState(0);
  const come = !!snap?.cloud_applied;
  const { data: made, loading } = useApi<Made[]>(come ? `/api/events/recent?kind=plan&limit=60&v=${snap.plan_version}` : null);
  const story = useMemo(() => (snap && come ? cloudOf(snap, Array.isArray(made) ? made : null) : null), [snap, come, made]);
  const box = useRef<HTMLElement>(null);

  const playNow = useCallback(() => {
    const top = (box.current?.getBoundingClientRect().top ?? 0) - (document.querySelector("header")?.getBoundingClientRect().bottom ?? 0) - 10;
    if (Math.abs(top) > 4) window.scrollBy({ top, behavior: calm() ? "auto" : "smooth" });
    setPlay((n) => n + 1);
  }, []);
  // The scene plays when the cloud comes while the page is open, and once for a visitor who arrives after it.
  const ready = !!story && !step && (made ? Array.isArray(made) && made.some((m) => m.version === snap?.plan_version) : !loading);
  useEffect(() => {
    if (snap && !come) mark(null);
    if (!picture || !ready || seen()) return;
    mark("1");
    const t = setTimeout(playNow, 0);
    return () => clearTimeout(t);
  }, [snap, come, ready, picture, playNow]);
  useEffect(() => {
    if (!picture) return;
    window.addEventListener(AGAIN, playNow);
    return () => window.removeEventListener(AGAIN, playNow);
  }, [picture, playNow]);

  if (!story && !step) return null;

  const replay = async () => {
    setFailed(null);
    try {
      setStep("A new day begins. Ramesh gives a missed call, books and pays.");
      await postJSON("/api/demo/reset");
      await farmerForTheCloud();
      sayForRamesh(null);
      setStep("The day runs until the cloud comes.");
      await postJSON("/api/demo/run_to", { hhmm: CLOUD.until });
      mark(null);
    } catch (e) {
      setFailed(e instanceof Error ? e.message : "The day could not be played. Please try again.");
    } finally {
      await reload();
      setStep(null);
    }
  };

  const told = story?.told;
  return (
    <section ref={box} aria-label="What the cloud did" data-testid="cloud" className="mb-5 overflow-hidden rounded-[20px] border-[3px] border-ink bg-night-2">
      {step ? (
        <p role="status" className="px-5 py-6 text-[18px]">{step}</p>
      ) : story && (
        <>
          {picture ? <CloudScene story={story} play={play} waiting={!play && !seen()} /> : (
            <p className="px-5 pt-4 text-[17px] leading-snug">
              {told ? <><b className="font-semibold">{short(told.name)}:</b> {told.parts.join(" → ")}</> : `A cloud came at ${spoken(story.at)}. Nobody had paid for these hours, so nobody was called.`}
            </p>
          )}
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 pb-3 pt-2 md:px-5">
            {picture ? <Btn onClick={playNow}>Watch again</Btn> : <Link href="/twin" className="text-[15px] text-water-ink underline underline-offset-4">See it as a picture</Link>}
            {!told && <Btn tone="water" onClick={replay}>Play the day with Ramesh in it</Btn>}
            {told && (
              <details className="min-w-0 open:basis-full">
                <summary className="flex min-h-9 cursor-pointer items-center text-[15px] text-water-ink underline underline-offset-4">What Saathi said</summary>
                <ul className="mt-1 flex flex-col divide-y divide-soil">
                  {told.calls.map((c, i) => (
                    <li key={i} className="grid gap-x-8 gap-y-1 py-2.5 md:grid-cols-[84px_1fr_1fr]">
                      <span className="text-[15px] text-mist">{spoken(c.at)}</span>
                      <p className="text-[15px] leading-relaxed">{plain(c.text_en ?? c.text)}</p>
                      {c.text_en && c.language !== "en" && <p lang={c.language} className="deva text-[15px] leading-relaxed text-fog">{c.text}</p>}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        </>
      )}
      {failed && <p role="alert" className="px-5 pb-3 text-[15px] text-fault">{failed}</p>}
    </section>
  );
}
