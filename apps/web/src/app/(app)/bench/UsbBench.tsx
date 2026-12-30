"use client";

import { useState } from "react";
import { Shell } from "@/components/Shell";
import { Btn, Empty, ErrorNote, Panel } from "@/components/ui";
import { ApiError, OPERATOR_TOKEN, postJSON, useApi } from "@/lib/api";
import { OUTCOME, stateText, type Usb } from "@/lib/bench";
import { CurrentChart } from "./CurrentChart";

type Booking = { id: string; pump_id: string; farmer: string; slot_start: string | null; slot_end: string | null; m3: number; status: string; paid: boolean; channel: string };

/** Harsh's boards on the table. A person starts and stops the pump at the keypad; this page listens, and keeps what was seen with the booking. */
export function UsbBench() {
  const { data: u, error, reload } = useApi<Usb>("/api/bench/usb", 300);
  const { data: all, reload: reloadBookings } = useApi<Booking[]>("/api/bookings", 2500);
  const [seen, setSeen] = useState(false);
  const [bLog, setBLog] = useState("");
  const [note, setNote] = useState("");
  const [dry, setDry] = useState<boolean | null>(null); // the tick just made, until the server has it
  const [busy, setBusy] = useState(false);
  const [no, setNo] = useState<string | null>(null);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setNo(null);
    try {
      await fn();
    } catch (e) {
      setNo(e instanceof ApiError ? e.message : "That did not work. Please try again.");
    } finally {
      setBusy(false);
      void reload();
      void reloadBookings();
    }
  };
  const post = (what: string, body: object) => postJSON(`/api/bench/usb/${what}`, body, OPERATOR_TOKEN);
  const link = (id: string) => act(async () => { await post("link", { booking_id: id }); setSeen(false); setBLog(""); setNote(""); });
  const bring = (id: string, file: File | undefined) => file && act(async () => { await post("bring", { booking_id: id, text: await file.text() }); setSeen(false); setBLog(""); setNote(""); });
  const pay = (id: string) => act(() => postJSON("/api/tools/record_payment", { args: { booking_id: id, method: "cash" }, confirm: true }, OPERATOR_TOKEN));

  const rehearseDry = (on: boolean) => {
    setDry(on);
    void act(async () => { await post("dry", { dry: on }); await reload(); }).finally(() => setDry(null));
  };

  const s = u?.sample ?? null, run = u?.run ?? null, r = run?.receipt ?? null;
  const replay = u?.source === "REPLAY";
  const running = !!u?.fresh && s?.state === "PUMP_RUN";
  const queue = (all ?? []).filter((x) => x.pump_id === "P1" && ["confirmed", "paid"].includes(x.status) && x.slot_start).sort((a, b) => a.slot_start!.localeCompare(b.slot_start!));
  const open = !!run && run.phase !== "closed" && !!run.started;
  const toClose = !!run && (run.phase === "ended" || (run.phase === "running" && !u?.fresh) || r?.outcome === "review");

  return (
    <Shell title="Real pump on the table" actions={<span data-testid="source" className={`num rounded-full border px-3 py-1 text-[14px] ${replay ? "border-fault/60 text-fault" : "border-leaf/40 text-leaf-ink"}`}>{replay ? "REPLAY, no real pump" : `USB_A${u?.port ? ` ${u.port.replace("/dev/", "")}` : ""}`}</span>}>
      <ErrorNote error={no ?? u?.error ?? error} />
      <div className="mt-3 grid min-w-0 gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="flex min-w-0 flex-col gap-4">
          <section aria-label="The pump now" data-testid="usb" data-state={u?.fresh ? s?.state : "stale"} data-phase={run?.phase ?? "none"}
            className={`rounded-[20px] border p-6 ${!u?.fresh ? "border-soil bg-night-2" : running ? "border-water bg-water/25" : ["DRY", "NO_FLOW", "CURRENT", "UNDERVOLTAGE", "OVERVOLTAGE", "LINK_LOST"].includes(s?.state ?? "") ? "border-fault/60 bg-fault/10" : "border-soil bg-night-2"}`}>
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
              <div className="text-[16px]">{run ? <>Booking <strong className="num text-[22px]">{run.booking_id}</strong> · {run.farmer} · pump P1 · {run.slot[0]} to {run.slot[1]}</> : "No booking is linked yet. Choose one below."}</div>
              {s && <div className="num text-[14px] text-mist">{u?.fresh ? "live" : `last seen ${u?.last_seen_s?.toFixed(0)} s ago`}</div>}
            </div>
            <div className="mt-4 text-3xl font-semibold leading-tight md:text-4xl" role="status">{!s ? "Waiting for the first line of ESP32 A" : u?.fresh ? stateText(s.state) : "No news from the pump"}</div>
            {s && <div className="num mt-1 text-[15px] text-mist">{u?.fresh ? s.state : `The last word was ${s.state}. What happened since is not known.`}</div>}
            {run?.started && (
              <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
                <Fact name="Time run" value={`${(r ? r.duration_ms / 1000 : run.seconds).toFixed(1)} s`} />
                <Fact name="Flow pulses" value={(r ? r.pulse_delta : run.pulses)?.toString() ?? "not known"} />
                <Fact name="Pump on" value={run.started} />
                <Fact name="Pump off" value={run.ended ?? "–"} />
              </dl>
            )}
            {run?.phase === "linked" && <p className="mt-4 text-[15px]">At the keypad: <strong className="num">1 #</strong>, then the arming at board B, then <strong className="num">1 #</strong> again. The next run of the pump is recorded for this booking. <strong className="num">*</strong> stops it.</p>}
          </section>

          {toClose && run && (
            <Panel title={r ? "Complete the evidence" : "Close this run"}>
              <form className="flex flex-col gap-4 text-[15px]" onSubmit={(e) => { e.preventDefault(); void act(() => post("close", { water_seen: seen, b_log: bLog, note })); }}>
                <label className="flex items-start gap-3"><input type="checkbox" checked={seen} onChange={(e) => setSeen(e.target.checked)} className="mt-0.5 h-5 w-5 accent-sun" /> I saw the water arrive in the field</label>
                {run.started && (
                  <label className="flex flex-col gap-1">What board B printed after the run (its FLOW and DIAG lines)
                    <textarea value={bLog} onChange={(e) => setBLog(e.target.value)} rows={3} spellCheck={false} placeholder={"FLOW pulses=… duration_ms=…\nDIAG DONE valid=1 …"} className="num rounded-lg border border-soil bg-night px-3 py-2 text-[14px] text-ink" />
                  </label>
                )}
                {u?.sample_log && <div><Btn onClick={() => setBLog(u.sample_log!)}>Take the lines of the rehearsal</Btn></div>}
                <label className="flex flex-col gap-1">Note<input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} className="min-h-10 rounded-lg border border-soil bg-night px-3 text-ink" /></label>
                <div><Btn type="submit" tone="sun" disabled={busy}>Save the outcome</Btn></div>
              </form>
            </Panel>
          )}

          {r && (
            <section data-testid="outcome" data-outcome={r.outcome} className="rounded-[20px] border border-soil bg-night-2 p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-3"><h2 className="text-[22px] font-semibold">{OUTCOME[r.outcome]}</h2><span className="num text-[14px] text-mist">{r.booking_ref} · {r.run_id}{r.source === "REPLAY" && " · REPLAY"}</span></div>
              {[...r.to_check, ...r.missing.map((x) => `missing: ${x}`)].map((x) => <p key={x} className="mt-2 text-[15px] text-fault">{x}</p>)}
              <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
                <Fact name="Why it stopped" value={r.stop_reason ?? "not seen"} />
                <Fact name="Time run" value={`${(r.duration_ms / 1000).toFixed(2)} s`} />
                <Fact name="Flow pulses" value={r.pulse_delta?.toString() ?? "not known"} />
                <Fact name="Water" value="volume uncalibrated" />
                {r.min_mV !== null && <Fact name="Voltage" value={`${(r.min_mV / 1000).toFixed(2)} to ${(r.max_mV! / 1000).toFixed(2)} V`} />}
                {r.peak_abs_mA !== null && <Fact name="Highest current" value={`${r.peak_abs_mA} mA`} />}
                <Fact name="Seen by a person" value={r.water_observed ? "water arrived" : "no"} />
              </dl>
              <p className="mt-4 break-words text-[14px] text-mist">Figures from {r.figures_from}. {r.sync_status[0].toUpperCase() + r.sync_status.slice(1)}{r.evidence_file && <>, all lines in <span className="num break-all">{r.evidence_file}</span></>}. When {run?.farmer.split(" ")[0]} calls and asks whether the water came, this is the answer.</p>
            </section>
          )}

          <Panel title="Whose turn is it?" right={<span className="text-[14px] text-mist">pump P1, today</span>}>
            <ul className="divide-y divide-soil">
              {queue.map((x) => (
                <li key={x.id} className={`flex flex-wrap items-center gap-x-4 gap-y-2 py-3 ${run?.booking_id === x.id ? "font-medium" : ""}`}>
                  <div className="num w-32 shrink-0 text-[16px]">{x.slot_start} to {x.slot_end}</div>
                  <div className="min-w-0 flex-1 basis-48">
                    <div className="text-[16px]">{x.farmer} <span className="num text-mist">{x.id}</span></div>
                    <div className="text-[14px] font-normal text-mist">{x.channel === "ivr" ? "booked on the call" : "booked"}, {x.paid ? "paid" : "not paid yet"}</div>
                  </div>
                  {x.paid ? (
                    <>
                      <label className={`inline-flex min-h-9 cursor-pointer items-center rounded-full border border-soil px-4 text-[14px] font-medium text-fog focus-within:outline-2 hover:bg-night-3 ${busy || open ? "pointer-events-none opacity-40" : ""}`}>
                        Read a recording<input type="file" accept=".jsonl" disabled={busy || open} aria-label={`Read a recording of bridge.py for ${x.farmer}`} className="sr-only" onChange={(e) => { void bring(x.id, e.target.files?.[0]); e.target.value = ""; }} />
                      </label>
                      <Btn tone="sun" disabled={busy || open || !u?.fresh} onClick={() => void link(x.id)} ariaLabel={`Link the next run to ${x.farmer}`}>Link the next run</Btn>
                    </>
                  ) : <Btn disabled={busy} onClick={() => void pay(x.id)} ariaLabel={`Cash received from ${x.farmer}`}>Cash received</Btn>}
                </li>
              ))}
            </ul>
            {all && !queue.length && <Empty>Nobody has booked pump P1 today. Make a call on the farmer phone first.</Empty>}
          </Panel>
        </div>

        <div className="flex min-w-0 flex-col gap-4">
          <Panel title="What board B measures">
            {s ? (
              <div className={u?.fresh ? "" : "opacity-50"}>
                <dl className="mb-5 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
                  <Fact name="Well" value={s.float_raw ? "low" : "water"} />
                  <Fact name="Supply" value={`${(s.bus_mV / 1000).toFixed(2)} V`} />
                  <Fact name="Current" value={`${s.current_mA} mA`} />
                  <Fact name="Pump power set to" value={`${s.pwm_pct} %`} />
                  <Fact name="Knob" value={`${s.knob_pct} %`} />
                  <Fact name="Pulses since B started" value={`${s.pulses_total}`} />
                </dl>
                <CurrentChart rows={u?.chart ?? []} live={!!u?.fresh} />
              </div>
            ) : <Empty>Plug the USB cable of ESP32 A, the board with the keypad, into this laptop.</Empty>}
            {replay && <label className="mt-4 flex items-center gap-2 text-[15px]"><input type="checkbox" checked={dry ?? !!u?.dry} onChange={(e) => rehearseDry(e.target.checked)} className="h-5 w-5 accent-sun" /> Rehearse with low water</label>}
          </Panel>
          <Panel title="What happened">
            {u?.log?.length ? (
              <ol className="flex flex-col gap-1.5 text-[15px]">{[...u.log].reverse().map((x, i) => <li key={`${x.at}${i}`} className="flex gap-3"><span className="num shrink-0 text-mist">{x.at}</span><span className="min-w-0 break-words">{x.text}</span></li>)}</ol>
            ) : <p className="text-[15px] text-mist">Nothing yet.</p>}
          </Panel>
          <p className="text-[14px] text-mist">A person starts the pump at the keypad. This page cannot start or stop it. The knob stands for the sunlight, and a second ESP32 stands in for the Altivar drive.</p>
        </div>
      </div>
    </Shell>
  );
}

const Fact = ({ name, value }: { name: string; value: string }) => (
  <div className="min-w-0"><dt className="text-[14px] text-mist">{name}</dt><dd className="num break-words text-[18px] font-medium">{value}</dd></div>
);
