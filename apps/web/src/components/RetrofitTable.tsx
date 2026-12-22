"use client";

import { Panel, SourceTag } from "@/components/ui";
import { fmt, useApi } from "@/lib/api";

type RetrofitRes = {
  rows: { what: string; altivar: string; kit: string }[];
  bom?: { item: string; rs: number }[];
  bom_total_rs?: number;
  bom_note?: string;
};

/** What SinchaiSlot can do on an Altivar Solar drive, and on another vendor's controller through the Edge kit. */
export function RetrofitTable({ id = "retrofit" }: { id?: string }) {
  const { data } = useApi<RetrofitRes>("/api/retrofit");
  return (
    <Panel id={id} title="Does it work on my existing pump?">
      <p className="max-w-3xl text-[14px] leading-relaxed text-fog">
        Yes, with less control. Most installed pumps run on other vendors&apos; controllers with no data port. The Edge kit treats that
        controller as a closed box: a relay on its remote-stop input runs it, an energy meter sees it, and an optional flow meter counts the
        water. Booking, unlock codes, the groundwater cap and receipts work the same; what needs the drive itself does not.
      </p>
      <div className="mt-4 overflow-x-auto" role="region" tabIndex={0} aria-label="Capabilities: Altivar Solar compared with the Edge kit">
        <table className="w-full min-w-[640px] text-left text-[14px]">
          <thead>
            <tr className="border-b border-soil text-[13px] text-mist">
              <th className="py-2 pr-4 font-normal">What it does</th>
              <th className="py-2 pr-4 font-normal"><span className="text-se-ink">Altivar Solar</span> (native)</th>
              <th className="py-2 font-normal">Edge kit (any controller)</th>
            </tr>
          </thead>
          <tbody>
            {(data?.rows ?? []).map((r) => {
              const no = /^No\b|^Panels only|^Only with/.test(r.kit);
              return (
                <tr key={r.what} className="border-b border-soil/60 align-top">
                  <td className="py-2 pr-4 text-ink">{r.what}</td>
                  <td className="py-2 pr-4 text-fog">{r.altivar}</td>
                  <td className={`py-2 ${no ? "text-mist" : "text-fog"}`}>{r.kit}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {data?.bom && (
        <details className="mt-4 text-[13px]">
          <summary className="cursor-pointer text-fog underline underline-offset-4">
            Estimated retrofit BOM ({fmt.rs(data.bom_total_rs)} assumption) <SourceTag kind="assumption" className="ml-1" />
          </summary>
          <table className="mt-2 w-full max-w-2xl text-left text-[13px]">
            <tbody>
              {data.bom.map((b) => (
                <tr key={b.item} className="border-t border-soil/60">
                  <td className="py-1.5 pr-4 text-fog">{b.item}</td>
                  <td className="num py-1.5 text-right text-ink">{fmt.rs(b.rs)}</td>
                </tr>
              ))}
              <tr className="border-t border-soil font-semibold">
                <td className="py-1.5 pr-4 text-ink">Total estimated retrofit kit</td>
                <td className="num py-1.5 text-right text-ink">{fmt.rs(data.bom_total_rs)}</td>
              </tr>
            </tbody>
          </table>
          {data.bom_note && <p className="mt-1.5 text-[12px] text-mist">{data.bom_note}</p>}
        </details>
      )}
      <p className="mt-3 text-[12px] text-mist">Both paths run the same Edge code (services/devices: adapter.py, edge_kit.py) and are tested on simulated hardware.</p>
    </Panel>
  );
}
