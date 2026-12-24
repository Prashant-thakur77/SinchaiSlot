// Pictures for the slide deck, taken from the running app: node scripts/deck-shots.mjs [base url] [out dir]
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
/** `target` by itself, cut to its top `height` pixels when a height is given, with `room` pixels of its panel around it. */
async function cut(page, name, target, height, room = 0) {
  await target.waitFor();
  await page.addStyleTag({ content: "nextjs-portal{display:none}" });
  await target.scrollIntoViewIfNeeded();
  const b = await target.boundingBox();
  await page.screenshot({ path: path.join(out, name), clip: { x: b.x - room, y: b.y - room, width: b.width + 2 * room, height: Math.min(b.height, height ?? b.height) + 2 * room } });
}

const runTo = (page, hhmm) => page.evaluate((t) => fetch("/api/demo/run_to", { method: "POST", headers: { "Content-Type": "application/json", "X-Village": document.cookie.match(/village=([a-z0-9]+)/)[1] }, body: JSON.stringify({ hhmm: t }) }).then((r) => r.ok), hhmm);

// One booking carries through the four pictures: Ramesh calls, says yes and pays; his field is in the plan; it gets water; the receipt.
const phone = await open("/phone", 1280, 900);
await phone.getByRole("button", { name: "Missed call" }).click();
await phone.getByText("Waiting for confirmation").waitFor();
await phone.waitForTimeout(800);
await cut(phone, "phone.png", phone.locator(".device"), 238);
await phone.getByRole("group", { name: "Keypad" }).getByRole("button", { name: "1", exact: true }).click();
await phone.getByText("confirmed by farmer").waitFor();
await phone.getByRole("button", { name: /^Pay/ }).first().click();
await phone.getByText("Unlock code").waitFor();

// 9:50: a neighbour's field is full early, Ramesh moves forward and the mill gets the sun he leaves.
await runTo(phone, "09:50");
const plan = await open("/planner", 440, 1200);
await plan.addStyleTag({ content: "nextjs-portal{display:none}body{background:#fffcf4!important}" });
await cut(plan, "plan.png", plan.getByRole("heading", { name: "Who gets the sun, half hour by half hour" }).locator(".."), undefined, 10);
await plan.close();

await runTo(phone, "11:20");
const drive = await open("/drive", 430, 900);
await cut(drive, "drive.png", drive.locator(".device").first(), 224);
await drive.close();

await runTo(phone, "14:10");
await phone.close();
const receipt = await open("/ledger", 1280, 900);
await cut(receipt, "receipt.png", receipt.locator("[aria-label^='Receipt ']").first());
await browser.close();
