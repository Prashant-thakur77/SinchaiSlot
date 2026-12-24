import { chromium } from "playwright"; import fs from "node:fs";
const [inp, out] = process.argv.slice(2);
const fonts = "https://fonts.googleapis.com/css2?family=Yatra+One&family=Mukta:wght@400;600;700&display=swap";
const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1700, height: 1300 }, deviceScaleFactor: 1.5 });
await p.setContent(`<html><head><link rel="stylesheet" href="${fonts}"></head><body style="margin:0">${fs.readFileSync(inp, "utf8")}</body></html>`, { waitUntil: "networkidle" });
await p.evaluate(() => document.fonts.ready);
await p.locator("svg").screenshot({ path: out }); await b.close();
