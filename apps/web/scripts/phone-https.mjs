// A phone gives its microphone only to an https page. This puts https in front of the web app for phones on the same
// Wi-Fi: `make phone`. The certificate is made here, so the phone shows a warning once: Advanced, then Proceed.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { request } from "node:http";
import { createServer } from "node:https";
import { networkInterfaces } from "node:os";
import { join } from "node:path";

const to = Number(process.env.WEB_PORT ?? 3000);
const port = Number(process.env.HTTPS_PORT ?? 3443);
const host = process.env.HTTPS_HOST ?? Object.values(networkInterfaces()).flat().find((n) => n?.family === "IPv4" && !n.internal)?.address ?? "127.0.0.1";
const dir = join(import.meta.dirname, "../../../data_cache/https");
const [key, cert] = [join(dir, `${host}.key.pem`), join(dir, `${host}.pem`)];
if (!existsSync(cert)) {
  mkdirSync(dir, { recursive: true });
  execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "90", "-subj", "/CN=SinchaiSlot demo", "-addext", `subjectAltName=IP:${host}`, "-keyout", key, "-out", cert], { stdio: "ignore" });
}
createServer({ key: readFileSync(key), cert: readFileSync(cert) }, (req, res) => {
  const up = request({ host: "localhost", port: to, path: req.url, method: req.method, headers: req.headers }, (r) => {
    res.writeHead(r.statusCode ?? 502, r.headers);
    r.pipe(res);
  });
  up.on("error", () => { if (!res.headersSent) res.writeHead(502, { "Content-Type": "text/plain" }); res.end(`The web app does not answer on port ${to}.`); });
  res.on("close", () => up.destroy());
  req.pipe(up);
}).listen(port, host, () => console.log(`Open https://${host}:${port} on this computer; its QR code then leads a phone on the same Wi-Fi to the same place.`));
