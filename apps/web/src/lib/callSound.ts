"use client";

/**
 * The sound of a phone call in the browser: the tones, Saathi's voice, and the farmer's answer.
 * A browser plays sound only after a press, so `wake()` belongs in the click that starts or answers a call.
 */
let ctx: AudioContext | null = null;

export function wake(): void {
  ctx ??= new AudioContext();
  if (ctx.state !== "running") void ctx.resume();
}

type Stop = () => void;

/** Two sine tones, on and off, until it is stopped. */
function tones(freqs: number[], pattern: [on: number, off: number][], loud: number): Stop {
  const c = ctx;
  if (!c) return () => {};
  const gain = c.createGain();
  gain.gain.value = 0;
  gain.connect(c.destination);
  const osc = freqs.map((f) => { const o = c.createOscillator(); o.frequency.value = f; o.connect(gain); o.start(); return o; });
  let t = c.currentTime + 0.05;
  for (let i = 0; i < 40; i++) {
    for (const [on, off] of pattern) {
      gain.gain.setTargetAtTime(loud, t, 0.01);
      gain.gain.setTargetAtTime(0, t + on, 0.01);
      t += on + off;
    }
  }
  return () => { gain.gain.cancelScheduledValues(0); gain.disconnect(); osc.forEach((o) => o.stop()); };
}

/** What the caller hears while the other phone rings: the Indian tone, 0.4 s on, 0.2 off, 0.4 on, 2 off. */
export const ringback = (): Stop => tones([400, 425], [[0.4, 0.2], [0.4, 2]], 0.08);

/** The farmer's phone rings, and shakes where it can. */
export function ringtone(): Stop {
  const stop = tones([660, 880], [[0.18, 0.08], [0.18, 0.08], [0.18, 0.08], [0.18, 1.1]], 0.16);
  const shake = () => navigator.vibrate?.([400, 200, 400]);
  shake();
  const again = setInterval(shake, 2000);
  return () => { stop(); clearInterval(again); navigator.vibrate?.(0); };
}

/** A short tone: a key, or the end of the call. */
export function beep(freqs: number[] = [697, 1209], s = 0.12): void {
  const stop = tones(freqs, [[s, 60]], 0.07);
  setTimeout(stop, s * 1000 + 150);
}

/** Plays a recording to its end. The promise settles also when it is stopped. */
export async function play(sound: ArrayBuffer, stopped: AbortSignal): Promise<void> {
  if (!ctx || stopped.aborted) return;
  if (ctx.state !== "running") await ctx.resume();
  const buffer = await ctx.decodeAudioData(sound.slice(0));
  if (stopped.aborted) return;
  const src = ctx.createBufferSource();
  src.buffer = buffer;
  src.connect(ctx.destination);
  await new Promise<void>((done) => {
    src.onended = () => done();
    stopped.addEventListener("abort", () => { try { src.stop(); } catch {} done(); }, { once: true });
    src.start();
  });
}

export const canRecord = () => typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";

export const openMic = () => navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });

const PAUSE_MS = 1100; // so long a silence after speech ends the answer
const NOBODY_MS = 8000; // nobody spoke
const LONGEST_MS = 15_000; // the recogniser takes 30 s; no answer on this call needs half of it
const TICK_MS = 50;

/**
 * Listens until the farmer has finished: speech, then a pause. `level` moves the picture; `finish` ends the answer at
 * once, for a loud hall. Gives null when nobody spoke.
 */
export async function listen(mic: MediaStream, opts: { stopped: AbortSignal; finish: AbortSignal; level: (x: number) => void }): Promise<Blob | null> {
  if (!ctx || opts.stopped.aborted) return null;
  if (ctx.state !== "running") await ctx.resume();
  const src = ctx.createMediaStreamSource(mic);
  const an = ctx.createAnalyser();
  an.fftSize = 1024;
  src.connect(an);
  const wave = new Float32Array(an.fftSize);
  const mime = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"].find((m) => MediaRecorder.isTypeSupported(m));
  const rec = new MediaRecorder(mic, mime ? { mimeType: mime, audioBitsPerSecond: 48_000 } : undefined);
  const parts: Blob[] = [];
  rec.ondataavailable = (e) => { if (e.data.size) parts.push(e.data); };
  const ended = new Promise<void>((done) => { rec.onstop = () => done(); });
  rec.start();
  const began = performance.now();
  let floor = 0.01; // the noise of the room: falls at once, rises slowly
  let spokeMs = 0;
  let lastLoud = 0;
  const spoke = await new Promise<boolean>((done) => {
    const end = (yes: boolean) => { clearInterval(t); done(yes); };
    const t = setInterval(() => {
      an.getFloatTimeDomainData(wave);
      const rms = Math.sqrt(wave.reduce((a, x) => a + x * x, 0) / wave.length);
      floor = rms < floor ? rms : floor + (Math.min(rms, 0.05) - floor) * 0.01;
      const now = performance.now();
      opts.level(Math.min(1, rms * 12));
      if (rms > Math.max(0.012, floor * 2.5)) { spokeMs += TICK_MS; lastLoud = now; }
      const heard = spokeMs >= 150; // a click or a cough is shorter
      if (opts.stopped.aborted) end(false);
      else if (opts.finish.aborted) end(true);
      else if (heard && now - lastLoud > PAUSE_MS) end(true);
      else if (now - began > LONGEST_MS) end(heard);
      else if (!heard && now - began > NOBODY_MS) end(false);
    }, TICK_MS);
  });
  opts.level(0);
  if (rec.state !== "inactive") rec.stop();
  await ended;
  src.disconnect();
  return spoke && parts.length ? new Blob(parts, { type: rec.mimeType || mime || "audio/webm" }) : null;
}

export async function base64(b: Blob): Promise<string> {
  const bytes = new Uint8Array(await b.arrayBuffer());
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}
