// Pages are static files; only /api and /health reach this Worker, which forwards them to the Python API.
// Bodies are streamed, so the server-sent events feed works through it.
const worker = {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!url.pathname.startsWith("/api/") && url.pathname !== "/health") return env.ASSETS.fetch(request);
    const ask = () => {
      const req = new Request(new URL(url.pathname + url.search, env.API_ORIGIN), request);
      req.headers.set("X-Client-IP", request.headers.get("CF-Connecting-IP") ?? "unknown");
      return fetch(req);
    };
    try {
      return await ask();
    } catch {
      // A dropped connection. Reading again is safe; anything else could be done twice, so the visitor decides.
      if (request.method === "GET") {
        try {
          return await ask();
        } catch {}
      }
      return Response.json({ detail: "The server is not answering. Please try again in a moment." }, { status: 503, headers: { "Cache-Control": "no-store" } });
    }
  },
};

export default worker;
