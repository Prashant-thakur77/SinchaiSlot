"use client";

import { Panel } from "@/components/ui";
import { useApi } from "@/lib/api";

/** What SinchaiSlot can do on an Altivar Solar drive, and on another vendor's controller through the Edge kit. */
export function RetrofitTable({ id = "retrofit" }: { id?: string }) {
  const { data } = useApi<{ rows: { what: string; altivar: string; kit: string }[] }>("/api/retrofit");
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
      <p className="mt-3 text-[12px] text-mist">Both paths run the same Edge code (services/devices: adapter.py, edge_kit.py) and are tested on simulated hardware.</p>
    </Panel>
  );
}
