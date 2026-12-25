import Link from "next/link";
import { Motif } from "@/components/Art";
import { Mark } from "@/components/Shell";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-[70vh] max-w-xl flex-col justify-center gap-5 px-6 py-16">
      <Link href="/" aria-label="SinchaiSlot, home" className="flex min-h-11 items-center gap-2 self-start"><Mark /><span className="font-display text-[24px]">SinchaiSlot</span></Link>
      <Motif name="fish" size={132} />
      <h1 className="h-page">There is no field at this address</h1>
      <p className="text-[17px] leading-relaxed text-fog">The page has moved, or the address has a slip in it. The pump is easy to find:</p>
      <div className="flex flex-wrap gap-3">
        <Link href="/twin" className="rounded-full bg-ink px-6 py-3 text-[16px] font-medium text-paper hover:bg-fog">Today in the village</Link>
        <Link href="/judge" className="rounded-full border border-ink/40 px-6 py-3 text-[16px] hover:bg-ink/5">90-second tour</Link>
        <Link href="/" className="rounded-full border border-ink/40 px-6 py-3 text-[16px] hover:bg-ink/5">Start page</Link>
      </div>
    </main>
  );
}
