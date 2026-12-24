// Screenshots of every page at desktop and phone width, with every error the browser reports.
// node scripts/look.mjs <base url> <out dir> [path ...]
import { chromium } from "playwright";
import path from "node:path";
const [base, out, ...only] = process.argv.slice(2);
const pages = only.length ? only : ["/", "/judge", "/twin?live=1", "/planner", "/cluster", "/phone", "/mitra", "/hisaab", "/rollout", "/ledger", "/drive", "/lab", "/trace", "/passport", "/join", "/nowhere"];
const browser = await chromium.launch();
for (const [size, opts] of [["d", { viewport: { width: 1440, height: 900 } }], ["m", { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }]]) {
  const ctx = await browser.newContext({ ...opts, reducedMotion: "reduce" });
  for (const p of pages) {
    const page = await ctx.newPage();
    const bad = [];
    page.on("pageerror", (e) => bad.push(`error: ${e.message.slice(0, 160)}`));
    page.on("console", (m) => m.type() === "error" && bad.push(`console: ${m.text().slice(0, 160)}`));
    await page.goto(base + p, { waitUntil: "load" });
    await page.waitForTimeout(p.includes("live") ? 6000 : 2500);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    const name = `${size}-${p.replace(/\W+/g, "") || "home"}`;
    await page.screenshot({ path: path.join(out, `${name}.png`), fullPage: true });
    console.log(name, await page.evaluate(() => document.documentElement.scrollHeight), wide > 0 ? `WIDER THAN SCREEN by ${wide}` : "", ...bad);
    await page.close();
  }
  await ctx.close();
}
await browser.close();
