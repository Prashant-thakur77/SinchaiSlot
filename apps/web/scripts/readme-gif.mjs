// The moving picture at the top of the README, from the running app: node scripts/readme-gif.mjs [base url] [out.gif]
// One visitor's day, played through the app itself: morning plan, call, running drive, the cloud, receipt. Needs ffmpeg.
import { chromium } from "playwright";
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

const base = process.argv[2] ?? "http://localhost:3000";
const out = path.resolve(process.argv[3] ?? "../../docs/img/one-day.gif");
const dir = mkdtempSync(path.join(tmpdir(), "one-day-"));
const browser = await chromium.launch();
const visitor = await browser.newContext({ deviceScaleFactor: 2, reducedMotion: "reduce" });

async function open(url, width = 1280, height = 900) {
  const page = await visitor.newPage();
  await page.setViewportSize({ width, height });
  await page.goto(base + url, { waitUntil: "load" });
  await page.waitForTimeout(2500);
  await page.addStyleTag({ content: "nextjs-portal{display:none}" });
  return page;
}
const runTo = (page, hhmm) => page.evaluate((t) => fetch("/api/demo/run_to", { method: "POST", headers: { "Content-Type": "application/json", "X-Village": document.cookie.match(/village=([a-z0-9]+)/)[1] }, body: JSON.stringify({ hhmm: t }) }).then((r) => r.ok), hhmm);

/** The picture of `target`, cut to its top `height` pixels when a height is given. */
async function shot(target, height, room = 0) {
  await target.waitFor();
  await target.scrollIntoViewIfNeeded();
  const b = await target.boundingBox();
  const clip = height || room ? { x: b.x - room, y: b.y - room, width: b.width + 2 * room, height: Math.min(b.height, height ?? b.height) + 2 * room } : undefined;
  return (await (clip ? target.page().screenshot({ clip }) : target.screenshot())).toString("base64");
}
async function gantt() {
  const page = await open("/planner", 660, 1200);
  await page.addStyleTag({ content: "body{background:#fffcf4!important}" });
  const png = await shot(page.getByRole("heading", { name: "Who gets the sun, half hour by half hour" }).locator(".."), undefined, 10);
  await page.close();
  return png;
}

const morning = await gantt();
const phone = await open("/phone");
await phone.getByRole("button", { name: "Missed call" }).click();
await phone.getByText("Waiting for confirmation").waitFor();
await phone.waitForTimeout(800);
const call = await shot(phone.locator(".device"));
const english = (await phone.getByText("In English", { exact: true }).locator("..").innerText()).replace("In English", "").trim();
await phone.getByRole("group", { name: "Keypad" }).getByRole("button", { name: "1", exact: true }).click();
await phone.getByText("confirmed by farmer").waitFor();
await phone.getByRole("button", { name: /^Pay/ }).first().click();
await phone.getByText("Unlock code").waitFor();
const shared = await gantt();

await runTo(phone, "11:00");
const drive = await open("/drive");
const running = await shot(drive.locator(".device").first(), 222);
await drive.close();

await runTo(phone, "11:40");
const village = await open("/twin", 1000, 1000); // the painted scene, at its last picture
const cloud = await shot(village.getByTestId("cloud"));
await village.close();
await runTo(phone, "17:45");
const ledger = await open("/ledger");
const receipt = await shot(ledger.locator("[aria-label^='Receipt ']").first());
await phone.close();

const steps = [
  ["Water rides first", "One farmer has booked. The rest of the sun goes to the flour mill and the chaff cutter.", morning, 3.6],
  ["Ramesh gives a missed call", english, call, 6],
  ["Ramesh takes the empty seats", "One press for yes, then the payment. The machines make room for the field.", shared, 3.6],
  ["The meter counts, the drive checks", "A meter on the pipe counts the water. The speed and power of the Altivar Solar drive check the meter.", running, 3],
  ["11:30, a cloud", "The day is planned again, and everybody whose time moves gets a call.", cloud, 5],
  ["A receipt for every run", "Change one afterwards and the chain shows it.", receipt, 3.6],
];
const card = await visitor.newPage();
await card.setViewportSize({ width: 1200, height: 640 });
let list = "";
for (const [i, [title, line, png, seconds]] of steps.entries()) {
  await card.setContent(`<style>@import url('https://fonts.googleapis.com/css2?family=Yatra+One&family=Mukta:wght@400;600&display=swap');
    *{box-sizing:border-box;margin:0}body{width:1200px;height:640px;background:#fbf5e7;color:#2b2a1b;font-family:Mukta;display:grid;grid-template-columns:400px 1fr;gap:44px;padding:44px 48px;border-left:12px solid #eba63a}
    h1{font:400 48px/1.08 'Yatra One';margin-top:${line.length > 120 ? 28 : 96}px}p{font-size:${line.length > 120 ? 22 : 25}px;line-height:1.38;color:#443d2b;margin-top:18px}
    .dots{position:absolute;left:60px;bottom:48px;display:flex;gap:10px}.dots i{width:38px;height:8px;border-radius:4px;background:#e3d6b9}.dots i.on{background:#d98a1c}
    .pic{padding:0;display:flex;align-items:center;justify-content:center;min-width:0;min-height:0}img{width:${png === call ? "auto" : "100%"};max-width:100%;max-height:552px;object-fit:contain;border-radius:16px;box-shadow:0 14px 34px -18px rgba(80,60,20,.5)}</style>
    <div><h1>${title}</h1><p>${line}</p></div><div class="pic"><img src="data:image/png;base64,${png}"></div>
    <div class="dots">${steps.map((_, k) => `<i class="${k <= i ? "on" : ""}"></i>`).join("")}</div>`, { waitUntil: "networkidle" });
  await card.evaluate(() => document.fonts.ready);
  const file = path.join(dir, `${i}.png`);
  await card.screenshot({ path: file, scale: "css" });
  list += `file '${file}'\nduration ${seconds}\n`;
}
await browser.close();
writeFileSync(path.join(dir, "list.txt"), list + `file '${path.join(dir, `${steps.length - 1}.png`)}'\n`);
execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", path.join(dir, "list.txt"),
  "-vf", "split[a][b];[a]palettegen=max_colors=200:stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=4", "-fps_mode", "vfr", out]);
console.log(out, dir);
