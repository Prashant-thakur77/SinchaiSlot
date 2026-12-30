"use client";

import { useState } from "react";
import { Shell } from "@/components/Shell";
import { Btn, Empty, ErrorNote, Panel, SourceTag } from "@/components/ui";
import { UsbBench } from "./UsbBench";
import { ApiError, OPERATOR_TOKEN, postJSON, useApi } from "@/lib/api";
import { type Bench, clock, headline, tone, waterText } from "@/lib/bench";

type Booking = { id: string; pump_id: string; farmer: string; crop: string | null; slot_start: string | null; slot_end: string | null; m3: number; price_rs: number; status: string; paid: boolean; channel: string };

/** The operator's side of the bench (docs/bench.md): pick a booking, send it to the real small pump, watch it run and stop. */
export default function BenchPage() {
  const { data: b, error, reload } = useApi<Bench>("/api/bench", 700);
  const { data: all, reload: reloadBookings } = useApi<Booking[]>("/api/bookings", 2500);
  const [codes, setCodes] = useState<Record<string, string>>({});
  const [minutes, setMinutes] = useState(2);
  const [wait, setWait] = useState(1);
  const [askCode, setAskCode] = useState(false);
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
  const post = (what: string, body = {}) => act(() => postJSON(`/api/bench/${what}`, body, OPERATOR_TOKEN));
  const pay = (x: Booking) => act(async () => {
    const r = await postJSON<{ unlock_code: string }>("/api/tools/record_payment", { args: { booking_id: x.id, method: "cash" }, confirm: true }, OPERATOR_TOKEN);
    setCodes((c) => ({ ...c, [x.id]: r.unlock_code }));
  });

  const run = b?.run ?? null;
  const going = !!run && run.phase !== "over";
  // Farmers of the phone first: theirs is the booking that everybody in the room has just heard.
  const mine = (all ?? []).filter((x) => x.pump_id === "P1" && ["confirmed", "paid"].includes(x.status) && x.slot_start).sort((p, q) => Number(q.channel === "ivr") - Number(p.channel === "ivr") || q.id.localeCompare(p.id));
  const code = run && (run.phase === "locked" || run.phase === "sent") ? codes[run.booking_id] : undefined;

  if (b?.usb) return <UsbBench />;
  if (b && !b.on)
    return (
      <Shell title="Real pump on the table">
        <Empty>No pump is connected to this server. On the laptop beside the pump, start the app with <code className="num">make bench-usb</code>, or with <code className="num">make bench-replay</code> to rehearse without the hardware.</Empty>
      </Shell>
    );

  return (
    <Shell title="Real pump on the table" actions={b?.online ? <SourceTag kind={b.board === "simulated" ? "simulated" : "real"} /> : undefined}>
      <ErrorNote error={error ?? no} />
      <div className="mt-3 grid min-w-0 gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="flex min-w-0 flex-col gap-4">
          <section aria-label="The pump now" data-testid="bench" data-phase={b?.stopped ? "stopped" : run?.phase ?? "idle"} className={`rounded-[20px] border p-6 ${tone(b)}`}>
            <div className="text-[18px] font-semibold" role="status">{headline(b)}</div>
            {going && !b?.stopped && (
              <>
                <div className="num mt-2 text-7xl leading-none tracking-tight md:text-8xl">{clock(run.left_s)}</div>
                <div className="mt-2 text-[15px]">{run.phase === "running" ? "until the pump stops by itself" : run.phase === "starting" ? "left of this time" : `until ${run.start.slice(11, 16)}, when the pump starts`}</div>
                <div className="mt-4 h-3 overflow-hidden rounded-full bg-night-3" aria-hidden>
                  <div className="h-full bg-water-deep transition-[width] duration-700 ease-linear" style={{ width: `${run.phase === "running" ? 100 - (100 * run.left_s) / run.total_s : 0}%` }} />
                </div>
              </>
            )}
            {code && <p className="mt-4 text-[17px]">Code for the keypad: <strong className="num text-2xl tracking-widest">{code}</strong> and then #</p>}
            {going && run.wrong_code && <p className="mt-2 text-[15px] text-fault">The code that was typed is not the one of this booking.</p>}
            {run && (
              <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3 text-[15px] sm:grid-cols-4">
                <Fact name="For" value={run.test ? "Test run" : run.farmer ?? run.booking_id} />
                <Fact name="Pump on" value={run.started ?? "–"} />
                <Fact name="Pump off" value={run.stopped ?? "–"} />
                <Fact name="Water measured" value={waterText(run.litres)} />
              </dl>
            )}
            <div className="mt-5 flex flex-wrap gap-2">
              <Btn tone="fault" onClick={() => void post("stop")}>Stop the pump now</Btn>
              {b?.stopped && <Btn tone="sun" disabled={busy} onClick={() => void post("reset")}>I have looked at it: reset</Btn>}
              {going && !b?.stopped && <Btn disabled={busy} onClick={() => void post("cancel")}>Take the job back</Btn>}
            </div>
          </section>

          {run?.phase === "over" && !run.test && (run.receipt || run.note) && (
            <Panel title="Receipt" right={run.receipt && <span className="num text-[14px] text-mist">{run.receipt.receipt_id}</span>}>
              {run.receipt ? (
                <>
                  <p className="text-[16px]">{run.farmer}: <strong className="num">{run.receipt.m3.toFixed(1)} m³</strong>, {run.receipt.start} to {run.receipt.end}, ₹{run.receipt.amount_rs}</p>
                  <p className="mt-2 text-[14px] text-mist">The receipt is in the size of the village: {Math.round(run.total_s / 60)} minutes on the table stand for {run.slot?.join(" to ")}. The table itself measured {waterText(run.litres)} in {run.ran_s} seconds.</p>
                  <p className="num mt-2 break-all text-[14px] text-mist">Seal {run.receipt.hash.slice(0, 32)}…</p>
                </>
              ) : <p className="text-[15px]">{run.note}</p>}
            </Panel>
          )}

          <Panel title="Which booking should run?" right={<span className="text-[14px] text-mist">pump P1, today</span>}>
            <div className="flex flex-wrap items-end gap-4 text-[15px]">
              <Pick label="Starts" value={wait} set={setWait} options={[[1, "at the next minute"], [2, "in 2 minutes"], [3, "in 3 minutes"], [5, "in 5 minutes"]]} />
              <Pick label="Runs for" value={minutes} set={setMinutes} options={[[1, "1 minute"], [2, "2 minutes"], [3, "3 minutes"], [5, "5 minutes"]]} />
              <label className="flex min-h-10 items-center gap-2"><input type="checkbox" checked={askCode} onChange={(e) => setAskCode(e.target.checked)} className="h-5 w-5 accent-sun" /> Locked until the code is typed at the pump</label>
              <Btn disabled={busy || going} onClick={() => void post("send", { wait_min: wait, minutes })}>Test run without a booking</Btn>
            </div>
            <ul className="mt-4 divide-y divide-soil">
              {mine.map((x) => (
                <li key={x.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
                  <div className="min-w-0 flex-1 basis-56">
                    <div className="text-[16px] font-medium">{x.farmer}{x.channel === "ivr" && <span className="ml-2 rounded-full border border-water/40 px-2 py-px text-[14px] font-normal text-water-ink">booked on the call</span>}</div>
                    <div className="text-[14px] text-mist">{x.slot_start} to {x.slot_end} · {x.m3.toFixed(0)} m³ · ₹{Math.round(x.price_rs)}{codes[x.id] && <> · code <span className="num text-fog">{codes[x.id]}</span></>}</div>
                  </div>
                  {!x.paid && <Btn disabled={busy} onClick={() => void pay(x)} ariaLabel={`Cash received from ${x.farmer}`}>Cash received</Btn>}
                  <Btn tone="sun" disabled={busy || going || (!x.paid && !askCode)} onClick={() => void post("send", { booking_id: x.id, wait_min: wait, minutes, ask_code: askCode })} ariaLabel={`Send the booking of ${x.farmer} to the pump`}>Send to the pump</Btn>
                </li>
              ))}
            </ul>
            {all && !mine.length && <Empty>Nobody has booked pump P1 today. Make a call on the farmer phone first.</Empty>}
          </Panel>
        </div>

        <div className="flex min-w-0 flex-col gap-4">
          <Panel title="Connected?">
            <ul className="flex flex-col gap-2 text-[15px]">
              <Light on={!!b?.broker} name="Message broker on this laptop" />
              <Light on={!!b?.online} name={b?.board === "simulated" ? "Controller (simulated, no hardware)" : "ESP32 A, the controller, over Wi-Fi"} />
              <Light on={!!b?.drive} name={b?.board === "simulated" ? "Drive (simulated)" : "ESP32 B, in place of the Altivar, over RS-485"} />
              {b?.reading?.float_fitted && <Light on={!!b.reading.float_water} name={b.reading.float_water ? "Water in the well" : "The well is empty"} />}
            </ul>
            {b?.reading && (
              <dl className="mt-4 grid grid-cols-2 gap-3 text-[15px]">
                <Fact name="Current" value={b.reading.ma == null ? "no sensor" : `${b.reading.ma} mA`} />
                <Fact name="Flow" value={b.reading.flow_fitted === false ? "no sensor" : `${((b.reading.ml_min ?? 0) / 1000).toFixed(2)} L/min`} />
                <Fact name="Pump power" value={`${b.reading.pwm_pct ?? 0} %`} />
                {b.reading.sun_pct != null && <Fact name="Sunlight" value={`${b.reading.sun_pct} %`} />}
              </dl>
            )}
          </Panel>
          <Panel title="What happened">
            {b?.log.length ? (
              <ol className="flex flex-col gap-1.5 text-[15px]">
                {[...b.log].reverse().map((x, i) => <li key={`${x.at}${i}`} className="flex gap-3"><span className="num shrink-0 text-mist">{x.at}</span><span>{x.text}</span></li>)}
              </ol>
            ) : <p className="text-[15px] text-mist">Nothing yet.</p>}
          </Panel>
          <p className="text-[14px] text-mist">The pump, the water and the RS-485 messages are real when both boards are connected. The hours of a booking are shortened to minutes, and an ESP32 answers in place of the Altivar drive.</p>
        </div>
      </div>
    </Shell>
  );
}

const Fact = ({ name, value }: { name: string; value: string }) => (
  <div className="min-w-0"><dt className="text-[14px] opacity-80">{name}</dt><dd className="num break-words text-[18px] font-medium">{value}</dd></div>
);

const Light = ({ on, name }: { on: boolean; name: string }) => (
  <li className="flex items-center gap-2.5"><span aria-hidden className={`h-3 w-3 shrink-0 rounded-full ${on ? "bg-leaf" : "border border-mist"}`} /><span>{name}<span className="sr-only">: {on ? "yes" : "no"}</span></span></li>
);

const Pick = ({ label, value, set, options }: { label: string; value: number; set: (n: number) => void; options: [number, string][] }) => (
  <label className="flex flex-col gap-1 text-[14px] text-mist">{label}
    <select value={value} onChange={(e) => set(Number(e.target.value))} className="min-h-10 rounded-lg border border-soil bg-night px-2.5 text-[15px] text-ink">
      {options.map(([n, t]) => <option key={n} value={n}>{t}</option>)}
    </select>
  </label>
);
