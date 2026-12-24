// Pictures for the slide deck, taken from the running app: node scripts/deck-shots.mjs [base url] [out dir]
// Plays the day through the app itself: missed call, yes, payment, then the running drive and its receipt.
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import path from "node:path";

const base = process.argv[2] ?? "http://localhost:3000";
const out = path.resolve(process.argv[3] ?? "../../submission/deck/img");
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();

// One context for all pictures: each browser session gets its own village, and the day has to carry on from page to page.
const visitor = await browser.newContext({ deviceScaleFactor: 2, reducedMotion: "reduce" });

async function open(url, width, height) {
  const page = await visitor.newPage();
  await page.setViewportSize({ width, height });
  await page.goto(base + url, { waitUntil: "load" });
  await page.waitForTimeout(2500);
  return page;
}
/** A window of the page that starts a little above and left of `target`. */
async function shoot(page, name, target, width, height, dx = 16, dy = 16) {
  await target.waitFor();
  await page.addStyleTag({ content: "nextjs-portal{display:none}" });
  const b = await target.evaluate((e) => { const r = e.getBoundingClientRect(); return { x: r.x + scrollX, y: r.y + scrollY }; });
  await page.screenshot({ path: path.join(out, name), fullPage: true, clip: { x: Math.max(b.x - dx, 0), y: Math.max(b.y - dy, 0), width, height } });
  await page.close();
  console.log(name);
}

const home = await open("/", 1440, 1067);
await home.addStyleTag({ content: "nextjs-portal{display:none}" });
await home.screenshot({ path: path.join(out, "home.png") });
await home.close();

// The morning's plan, before Ramesh calls: one farmer's water, then the mill and the cutter.
const plan = await open("/planner", 760, 1000);
await plan.addStyleTag({ content: "form{display:none!important}" });
await shoot(plan, "plan.png", plan.getByRole("region", { name: "Today's plan" }), 740, 755, 10, 10);

const phone = await open("/phone", 1280, 900);
await phone.getByRole("button", { name: "Missed call" }).click();
await phone.getByText("Waiting for confirmation").waitFor();
await phone.waitForTimeout(800);
await shoot(phone, "phone.png", phone.locator(".device"), 320, 560, 10, 10);

const pay = await open("/phone", 1280, 900);
await pay.getByRole("button", { name: "Missed call" }).click();
await pay.getByText("Waiting for confirmation").waitFor();
await pay.getByRole("group", { name: "Keypad" }).getByRole("button", { name: "1", exact: true }).click();
await pay.getByText("confirmed by farmer").waitFor();
await pay.getByRole("button", { name: /^Pay/ }).first().click();
await pay.getByText("Unlock code").waitFor();
await pay.goto(base + "/twin", { waitUntil: "load" });
await pay.evaluate(() => fetch("/api/demo/run_to", { method: "POST", headers: { "Content-Type": "application/json", "X-Village": document.cookie.match(/village=([a-z0-9]+)/)[1] }, body: JSON.stringify({ hhmm: "14:10" }) }));
await pay.close();

const wiring = await open("/drive", 1500, 900);
await wiring.addStyleTag({ content: "nextjs-portal{display:none}" });
await wiring.locator("svg[aria-label^='Single-line diagram']:visible").first().screenshot({ path: path.join(out, "single-line.png") });
await wiring.close();

const drive = await open("/drive", 1280, 900);
await shoot(drive, "drive.png", drive.locator(".device").first(), 560, 571);

const receipt = await open("/ledger", 1280, 900);
await shoot(receipt, "receipt.png", receipt.locator("[aria-label^='Receipt ']").first(), 440, 449, 12, 12);
await browser.close();
