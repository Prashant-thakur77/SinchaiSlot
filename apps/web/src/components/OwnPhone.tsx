"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { Qr } from "@/components/Qr";
import { useApi, useNet } from "@/lib/api";
import { plain, spoken } from "@/lib/day";
import { bringCloud, firstDay, newDay, playDay, usePlaying } from "@/lib/play";
import type { Snapshot } from "@/lib/types";
import { joinLink } from "@/lib/village";

type Booked = { id: string; farmer_id: string; slot_start: string | null; slot_end: string | null; paid: boolean; status: string };
type Joined = { farmer_id: string; name: string };
const LAST_JOIN = "11:00"; // whoever joins later cannot book and pay before the cloud

/** A visitor's own phone in the story: it joins as a farmer of the village, books and pays, and the cloud makes it ring. */
export function OwnPhone({ scene = false, className = "" }: { scene?: boolean; className?: string }) {
  const box = useRef<HTMLElement>(null);
  const [seen, setSeen] = useState(false);
  const [link, setLink] = useState("");
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const away = useNet() !== "ok";
  const { data: snap, reload } = useApi<Snapshot>(seen ? "/api/state" : null, 2000);
  const { data: joined } = useApi<Joined[]>(seen ? "/api/events/recent?kind=joined&limit=20" : null, 2000);
  const { data: bookings } = useApi<Booked[]>(seen ? "/api/bookings" : null, 2000);
  const playing = usePlaying(snap?.clock);

  useEffect(() => {
    if (!box.current) return;
    const o = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setLink(joinLink()); setSeen(true); } }, { rootMargin: "300px" });
    o.observe(box.current);
    return () => o.disconnect();
  }, []);

  const people = Array.isArray(joined) ? [...new Map(joined.map((j) => [j.farmer_id, j])).values()] : [];
  const phones = people.map((p) => {
    const b = Array.isArray(bookings) ? bookings.find((x) => x.farmer_id === p.farmer_id && x.status !== "cancelled") : undefined;
    const rang = snap?.callbacks?.findLast((c) => c.farmer_id === p.farmer_id);
    return { ...p, first: p.name.split(" ")[0], b, rang };
  });
  const cloud = !!snap?.cloud_applied || !firstDay(snap);
  const late = !phones.length && !!snap?.clock && (cloud || snap.clock >= LAST_JOIN);
  const at = cloud && phones.length ? 4 : phones.some((p) => p.b?.paid) ? 3 : phones.length ? 2 : 1;
  const act = async (fn: () => Promise<unknown>) => {
    setFailed(null);
    try { await fn(); } catch (e) { setFailed(e instanceof Error ? e.message : "That did not work. Please try again."); } finally { void reload(); }
  };
  const again = () => act(() => playDay("The day starts again…", newDay));
  const first = phones[0];

  return (
    <section ref={box} id="your-phone" aria-labelledby="t-phone" data-testid="your-phone" className={`scroll-mt-24 ${className}`}>
      <h2 id="t-phone" className={scene ? "h-lead" : "h-chapter"}>Let the cloud ring your own phone</h2>
      <p className="mt-2 max-w-[58ch] text-[17px] leading-relaxed text-fog"><span className="max-md:hidden">Scan the code and your phone becomes a farmer&apos;s: book water on it, pay with test money, then send the cloud from here, and your phone gets the call with its new time.</span><span className="md:hidden">Become a farmer on this phone: book water, pay with test money, send the cloud, and the phone gets the call with its new time.</span></p>
      <div className="mt-5 grid items-start gap-x-10 gap-y-6 md:grid-cols-[auto_minmax(0,1fr)]">
        <div className="flex flex-col items-start gap-3">
          <div className="grid h-[228px] w-[228px] place-items-center rounded-[18px] border-[3px] border-ink bg-white p-2 max-md:hidden">
            {away ? <p className="px-4 text-center text-[15px] text-ink">This needs the live village, and it is not answering now.</p>
              : late ? <button data-aim="code" disabled={!!playing} onClick={again} className="min-h-12 rounded-full bg-sun px-6 text-[17px] font-semibold text-ink disabled:opacity-60">Show the code</button>
                : link ? <div data-aim="code"><Qr text={link} size={204} label="QR code: join this village with your phone" /></div> : null}
          </div>
          {late && !away && <p className="max-w-[228px] text-[14px] leading-snug text-mist max-md:hidden">{!firstDay(snap) ? "The cloud comes on the first day." : snap?.cloud_applied ? "The cloud has already come." : "The cloud is too close now."} The day then starts again at 6 am, so that you can book.</p>}
          {away ? <p className="rounded-2xl border border-soil bg-paper px-4 py-3 text-[16px] leading-snug text-ink md:hidden">This needs the live village, and it is not answering now.</p> : <a data-aim="code" href={link || "/join"} onClick={(e) => { if (!late) return; e.preventDefault(); void again().then(() => window.location.assign(link || "/join")); }} className="inline-flex min-h-12 items-center rounded-full bg-sun px-6 text-[17px] font-semibold text-ink md:hidden">Use this phone</a>}
          {away ? <Link href="/#story" className="py-2 text-[15px] text-water-ink underline underline-offset-4">Read the saved day instead</Link> : <button type="button" onClick={() => navigator.clipboard.writeText(link).then(() => setCopied(true)).catch(() => {})} className="min-h-10 text-[15px] text-water-ink underline underline-offset-4">{copied ? "Copied" : "Copy the link instead"}</button>}
        </div>
        <ol className="flex flex-col gap-4" aria-live="polite">
          <Step n={1} at={at} done={first && <>{phones.map((p) => p.name).join(" and ")}: that is {phones.length > 1 ? "who your phones are" : "you"} now.</>}><span className="max-md:hidden">Scan the code with the camera of your phone.</span><span className="md:hidden">Press Use this phone.</span></Step>
          <Step n={2} at={at} done={phones.filter((p) => p.b?.paid).map((p) => <span key={p.farmer_id} className="block">{p.first} has paid{p.b!.slot_start && p.b!.slot_end ? ` for ${spoken(p.b!.slot_start)} to ${spoken(p.b!.slot_end)}` : " for tomorrow"}.</span>)}><span className="max-md:hidden">On the phone press</span><span className="md:hidden">Press</span> Missed call, then 1, then Pay.</Step>
          <Step n={3} at={at} done={phones.map((p) => <span key={p.farmer_id} className="block">{p.rang ? `${p.first}'s phone: “${plain(p.rang.text_en ?? p.rang.text)}”` : `${p.first} was not called: this time did not change.`}</span>)}>Send the cloud<span className="max-md:hidden">, and look at your phone</span>.</Step>
          {!late && <li className="flex flex-wrap items-center gap-3 pl-11">
            {at < 4 ? (
              <button disabled={at < 3 || !!playing || away} onClick={() => act(() => bringCloud(snap))} className="min-h-12 rounded-full bg-ink px-6 text-[17px] font-medium text-paper disabled:bg-ink/15 disabled:text-ink/70">{playing ? "Playing the day…" : "Go to the cloud"}</button>
            ) : <button disabled={!!playing || away} onClick={again} className="min-h-12 rounded-full border border-ink/40 px-6 text-[16px] disabled:opacity-60">Once more from the morning</button>}
            {!scene && at === 4 && <Link href="/twin" className="text-[16px] underline underline-offset-4">See the cloud over the village</Link>}
          </li>}
          {failed && <li role="alert" className="text-[15px] text-fault">{failed}</li>}
        </ol>
      </div>
    </section>
  );
}

function Step({ n, at, children, done }: { n: number; at: number; children: ReactNode; done?: ReactNode }) {
  const over = at > n;
  return (
    <li aria-current={at === n ? "step" : undefined} className="flex gap-3">
      <span className={`num mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full border-2 text-[16px] font-semibold ${over ? "border-leaf-ink bg-leaf-ink text-white" : at === n ? "border-ink bg-sun text-ink" : "border-soil text-mist"}`} aria-hidden>{over ? "✓" : n}</span>
      <span className="min-w-0 pt-0.5">
        <span className={`block text-[18px] leading-snug ${at === n ? "font-semibold" : "text-fog"}`}>{children}</span>
        {over && done && <span className="mt-0.5 block text-[16px] leading-snug text-water-ink">{done}</span>}
      </span>
    </li>
  );
}
