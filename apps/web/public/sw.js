// Offline support for the operator app: app shell cache-first, API network-first with the last good response.
// A server that does not answer within SLOW_MS counts as away for this one question; its answer is kept for the next.
// It serves the operator app only. An old answer is marked X-Saved, so the page says it is old.
const SHELL = "sinchai-shell-v3";
const DATA = "sinchai-data-v3";
const SLOW_MS = 3500;
const WHOLE_SITE = new URL(self.registration.scope).pathname === "/"; // how older versions were registered
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(["/mitra", "/icon.svg", "/manifest.webmanifest"])).then(() => self.skipWaiting()));
});
/** One saved answer for each village: the village is named in a header, which a cache does not look at. */
const keyOf = (r) => {
  const u = new URL(r.url);
  u.searchParams.set("village", r.headers.get("X-Village") ?? "");
  return u.href;
};
const asSaved = async (r) => new Response(await r.blob(), { headers: { "Content-Type": "application/json", "X-Saved": "1" } });
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== SHELL && k !== DATA).map((k) => caches.delete(k)))).then(() => (WHOLE_SITE ? self.registration.unregister() : self.clients.claim())),
));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (WHOLE_SITE || e.request.method !== "GET" || url.pathname === "/api/events") return;
  if (url.pathname.startsWith("/api/")) {
    const kept = () => caches.match(keyOf(e.request));
    const live = fetch(e.request)
      .then(async (r) => {
        if (r.ok) {
          const copy = r.clone();
          caches.open(DATA).then((c) => c.put(keyOf(e.request), copy));
          return r;
        }
        const hit = r.status >= 500 && (await kept());
        return hit ? asSaved(hit) : r;
      })
      .catch(async () => {
        const hit = await kept();
        return hit ? asSaved(hit) : Response.error();
      });
    const slow = new Promise((done) => setTimeout(done, SLOW_MS)).then(kept).then((hit) => (hit ? asSaved(hit) : live));
    e.respondWith(Promise.race([live, slow]));
    e.waitUntil(live);
    return;
  }
  if (url.pathname.startsWith("/_next/") || url.pathname === "/mitra") {
    e.respondWith(
      caches.match(e.request).then((hit) => {
        const net = fetch(e.request).then((r) => {
          const copy = r.clone();
          caches.open(SHELL).then((c) => c.put(e.request, copy));
          return r;
        });
        return hit || net;
      }),
    );
  }
});
