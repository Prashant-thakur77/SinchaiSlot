import { step } from "@/lib/did";
import type { ToolCall } from "@/lib/types";

/** What was done in one turn, step by step, and which step waits for the farmer's yes. */
export function ToolList({ calls }: { calls: ToolCall[] }) {
  if (!calls.length) return <p className="text-[15px] text-mist">Only an answer this time. Nothing was booked or changed.</p>;
  return (
    <ol className="flex flex-col divide-y divide-soil">
      {calls.map((c, i) => (
        <li key={i} className="flex flex-wrap items-baseline justify-between gap-x-3 py-2 text-[15px] first:pt-0 last:pb-0">
          <span>{step(c.tool, c.needs_confirmation && !c.confirmed)}</span>
          {c.needs_confirmation && !c.confirmed && <span className="text-[14px] text-sun-ink">waits for the yes</span>}
          {c.confirmed && <span className="text-[14px] text-leaf-ink">confirmed by farmer</span>}
          {c.error && <span className="basis-full text-[14px] text-fault">{c.error}</span>}
        </li>
      ))}
    </ol>
  );
}
