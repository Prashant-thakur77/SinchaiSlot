"use client";

import { useSyncExternalStore } from "react";
import { getJSON, postJSON } from "@/lib/api";
import { CLOUD, RAMESH } from "@/lib/day";

type Booked = { id: string; pump_id: string; farmer_id: string; slot_end: string | null; paid: boolean; status: string };
const LAST_BOOKING = "11:00"; // later than this he could not pay in time for the cloud

let said: string | null = null;
const watchers = new Set<() => void>();
/** The one line that tells the visitor what was done for Ramesh; null takes it away again. */
export function sayForRamesh(line: string | null) {
  said = line;
  watchers.forEach((w) => w());
}
export const useRameshLine = () => useSyncExternalStore((w) => { watchers.add(w); return () => void watchers.delete(w); }, () => said, () => null);

async function prepare() {
  const { clock } = await getJSON<{ clock: string }>("/api/state");
  if (clock >= LAST_BOOKING) return;
  const look = () => getJSON<Booked[]>("/api/bookings");
  const today = await look();
  if (today.some((b) => b.pump_id === "P1" && b.paid && (b.slot_end ?? "") > CLOUD.at)) return;
  const his = (all: Booked[]) => all.find((b) => b.farmer_id === RAMESH && b.status !== "cancelled" && !b.paid);
  let booking = his(today);
  const booked = !!booking;
  if (!booking) {
    const call = await postJSON<{ session_id: string }>("/api/channels/ivr/missed_call", { farmer_id: RAMESH });
    await postJSON("/api/channels/ivr/say", { session_id: call.session_id, dtmf: "1" });
    booking = his(await look());
  }
  if (!booking) return;
  await postJSON("/api/tools/record_payment", { args: { booking_id: booking.id, method: "upi", farmer_id: RAMESH }, confirm: true });
  sayForRamesh(booked ? "Ramesh had booked but not paid, so we paid for him." : "Ramesh had not booked yet, so we booked and paid for him.");
}

let going: Promise<void> | null = null;
/** Before the cloud comes there must be a farmer to call. If nobody has paid for the afternoon, Ramesh books and pays. */
export function farmerForTheCloud(): Promise<void> {
  going ??= prepare().finally(() => { going = null; });
  return going;
}
