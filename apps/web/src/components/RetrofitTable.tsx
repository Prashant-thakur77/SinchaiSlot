"use client";

import { Panel } from "@/components/ui";
import { useApi } from "@/lib/api";
import { oneName } from "@/lib/words";

/** What SinchaiSlot can do on an Altivar Solar drive, and on another maker's solar drive. */
export function RetrofitTable({ id = "retrofit", fold = false }: { id?: string; fold?: boolean }) {
  const { data } = useApi<{ rows: { what: string; altivar: string; kit: string }[] }>("/api/retrofit");
  return (
    <Panel id={id} fold={fold} title="Does it work on my existing pump?" right={fold ? "Yes, with less control" : undefined}>
      <p className="max-w-3xl text-[15px] leading-relaxed text-fog">
        Yes, with less control. Most installed pumps run on other makers&apos; drives with no data port. Our box treats such a
        drive as a closed box: a relay on its remote-stop input runs it, an energy meter sees it, and a water meter, if there is one, counts
        the water. Booking, unlock codes, the groundwater limit and receipts work the same; what needs the drive itself does not.
      </p>
      <dl className="mt-3 md:hidden">
        {(data?.rows ?? []).map((r) => (
          <div key={r.what} className="border-t border-soil py-2.5 text-[15px]">
            <dt className="font-medium text-ink">{oneName(r.what)}</dt>
            <dd className="mt-1 text-fog"><span className="text-se-ink">Altivar Solar:</span> {oneName(r.altivar)}</dd>
            <dd className="mt-0.5 text-fog"><span className="text-mist">Another maker&apos;s drive:</span> {oneName(r.kit)}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-4 hidden overflow-x-auto md:block" role="region" tabIndex={0} aria-label="What works on an Altivar Solar and on another maker's drive">
        <table className="w-full min-w-[640px] text-left text-[14px]">
          <thead>
            <tr className="border-b border-soil text-[14px] text-mist">
              <th className="py-2 pr-4 font-normal">What it does</th>
              <th className="py-2 pr-4 font-normal">On an <span className="text-se-ink">Altivar Solar</span></th>
              <th className="py-2 font-normal">On another maker&apos;s drive</th>
            </tr>
          </thead>
          <tbody>
            {(data?.rows ?? []).map((r) => {
              const no = /^No\b|^Panels only|^Only with/.test(r.kit);
              return (
                <tr key={r.what} className="border-b border-soil/60 align-top">
                  <td className="py-2 pr-4 text-ink">{oneName(r.what)}</td>
                  <td className="py-2 pr-4 text-fog">{oneName(r.altivar)}</td>
                  <td className={`py-2 ${no ? "text-mist" : "text-fog"}`}>{oneName(r.kit)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-[14px] text-mist">The same program runs in the box for both. Both ways were tested on simulated hardware only.</p>
    </Panel>
  );
}
