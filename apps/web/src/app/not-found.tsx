import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-[70vh] max-w-xl flex-col justify-center gap-5 px-6 py-16">
      <h1 className="h-page">No page at this address</h1>
      <p className="text-[17px] leading-relaxed text-fog">The link may be old. These go to the parts people look for most.</p>
      <div className="flex flex-wrap gap-3">
        <Link href="/twin" className="rounded-full bg-ink px-6 py-3 text-[16px] font-medium text-paper hover:bg-fog">Today in the village</Link>
        <Link href="/judge" className="rounded-full border border-ink/40 px-6 py-3 text-[16px] hover:bg-ink/5">90-second tour</Link>
        <Link href="/" className="rounded-full border border-ink/40 px-6 py-3 text-[16px] hover:bg-ink/5">Start page</Link>
      </div>
    </main>
  );
}
