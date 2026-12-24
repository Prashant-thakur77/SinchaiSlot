"use client";

import { useState } from "react";
import { Btn } from "@/components/ui";
import { getJSON, postJSON } from "@/lib/api";
import { CLOUD, RAMESH } from "@/lib/day";
import type { Snapshot } from "@/lib/types";

/** After the cloud: who was called and what they were told. When nobody had paid it offers the day with a farmer in it. */
export function CloudStory({ snap, reload }: { snap: Snapshot | null; reload: () => unknown }) {
  const [step, setStep] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  if (!snap?.cloud_applied && !step) return null;
  const calls = (snap?.callbacks ?? []).filter((c) => c.at >= CLOUD.at && ["moved", "dropped", "added", "less"].includes(c.change.kind));

  const replay = async () => {
    setFailed(null);
    try {
      setStep("06:00, a new day. Ramesh gives a missed call.");
      await postJSON("/api/demo/reset");
      const call = await postJSON<{ session_id: string }>("/api/channels/ivr/missed_call", { farmer_id: RAMESH });
      setStep("Saathi calls back with a time and a price. Ramesh presses 1.");
      await postJSON("/api/channels/ivr/say", { session_id: call.session_id, dtmf: "1" });
      const { bookings } = await getJSON<{ bookings: { id: string }[] }>(`/api/farmers/${RAMESH}`);
      setStep("Ramesh pays and gets the code for the pump.");
      await postJSON("/api/tools/record_payment", { args: { booking_id: bookings[0].id, method: "upi", farmer_id: RAMESH }, confirm: true });
      setStep(`The day runs to ${CLOUD.until}…`);
      await postJSON("/api/demo/run_to", { hhmm: CLOUD.until });
    } catch (e) {
      setFailed(e instanceof Error ? e.message : "The day could not be played. Please try again.");
    } finally {
      setStep(null);
      void reload();
    }
  };

  return (
    <section aria-label="What the cloud did" data-testid="cloud" role="status" className="mb-5 rounded-[20px] border border-water/60 bg-water/10 px-5 py-4">
      {step ? (
        <p className="text-[17px] text-ink">{step}</p>
      ) : calls.length > 0 ? (
        <>
          <h2 className="text-[18px] font-semibold text-ink">{CLOUD.at}, a cloud. The plan was made again and Saathi called {calls.map((c) => c.name).join(" and ")}.</h2>
          {calls.map((c, i) => (
            <div key={i} className="mt-3 grid gap-x-8 gap-y-1 md:grid-cols-2">
              <p lang={c.language} className="deva text-[16px] leading-relaxed text-ink">{c.text}</p>
              <p className="text-[15px] leading-relaxed text-fog">{c.text_en}</p>
            </div>
          ))}
        </>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="max-w-[62ch] text-[16px] leading-relaxed text-ink">{CLOUD.at}, a cloud. It took sun from the machines and not from a farmer. Nobody had paid for these hours, so nobody was called.</p>
          <Btn tone="water" onClick={replay}>Play the day with Ramesh in it</Btn>
        </div>
      )}
      {failed && <p role="alert" className="mt-2 text-[15px] text-fault">{failed}</p>}
    </section>
  );
}
