"use client";

/**
 * Every visitor has a private copy of the demo village on the server, named by a short code in a cookie. A link with
 * `?village=<code>` puts a second device (a phone that scanned the code) into the same village.
 */
const KEY = "village";
const VALID = /^[a-z0-9]{6,12}$/;
const LETTERS = "abcdefghjkmnpqrstuvwxyz23456789";

export function randomCode(n = 8): string {
  const b = crypto.getRandomValues(new Uint8Array(n));
  return Array.from(b, (x) => LETTERS[x % LETTERS.length]).join("");
}

function save(code: string) {
  const secure = location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${KEY}=${code}; path=/; max-age=172800; SameSite=Lax${secure}`;
}

let current: string | null = null;

/** The code of this browser's village; made on first use. Empty during server rendering. */
export function villageCode(): string {
  if (typeof document === "undefined") return "";
  if (current) return current;
  const fromLink = new URLSearchParams(location.search).get(KEY) ?? "";
  const fromCookie = document.cookie.match(/(?:^|; )village=([a-z0-9]+)/)?.[1] ?? "";
  current = [fromLink, fromCookie].find((c) => VALID.test(c)) ?? randomCode();
  if (current !== fromCookie) save(current);
  return current;
}

/** This device's own id inside a village: one phone plays one farmer. */
export function deviceCode(): string {
  let d = localStorage.getItem("device") ?? "";
  if (!VALID.test(d)) {
    d = randomCode(12);
    localStorage.setItem("device", d);
  }
  return d;
}

export const joinLink = () => `${location.origin}/join?village=${villageCode()}`;
