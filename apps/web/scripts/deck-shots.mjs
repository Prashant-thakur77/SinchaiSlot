// Pictures for the slide deck, taken from the running app: node scripts/deck-shots.mjs [base url] [out dir]
import { chromium } from "playwright";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { renderSVG } from "uqr";

const base = process.argv[2] ?? "http://localhost:3000";
const out = path.resolve(process.argv[3] ?? "../../submission/deck/img");
const LIVE = "https://sinchaislot.prashantthakur.dev/judge";
mkdirSync(out, { recursive: true });
writeFileSync(path.join(out, "qr.svg"), renderSVG(LIVE, { ecc: "M", border: 3 }));

const browser = await chromium.launch();
// One context for all pictures: each browser session gets its own village, and the day has to carry on from page to page.
const visitor = await browser.newContext({ deviceScaleFactor: 3, reducedMotion: "reduce" });

async function open(url, width, height) {
  const page = await visitor.newPage();
  await page.setViewportSize({ width, height });
  await page.goto(base + url, { waitUntil: "load" });
  await page.addStyleTag({ content: "nextjs-portal{display:none}" });
  await page.waitForTimeout(2000);
  return page;
}
/** Only what the farmer hears: the line before it is about the call itself. */
const spokenOnly = (page) => page.getByText(/^missed call received/).filter({ visible: true }).first().evaluate((e) => { e.style.display = "none"; });
const take = async (target, name) => {
  await target.scrollIntoViewIfNeeded();
  await target.screenshot({ path: path.join(out, name), animations: "disabled", omitBackground: true });
  console.log(name);
};

// The no and the yes, each on the farmer's own phone.
const phone = await open("/phone", 1280, 1000);
const device = phone.locator(".device").first();
await phone.getByRole("button", { name: /^Ring as .+, who hears no$/ }).click();
await phone.getByTestId("talk").getByText(/the solar pump cannot fill/).waitFor();
await phone.waitForTimeout(800);
await spokenOnly(phone);
await take(device, "phone-no.png");
await phone.reload();
await phone.waitForTimeout(1500);
await phone.getByRole("combobox", { name: "Farmer" }).selectOption("H01");
await phone.getByRole("button", { name: "Missed call" }).click();
await phone.getByText("Waiting for confirmation").waitFor();
await phone.waitForTimeout(800);
await spokenOnly(phone);
await take(device, "phone-yes.png");
await phone.close();

// The cloud: Ramesh books and pays, the plan is made again, his phone rings.
const twin = await open("/twin", 1180, 1000);
await twin.getByRole("button", { name: "Go to the cloud" }).filter({ visible: true }).first().click();
const cloud = twin.getByTestId("cloud");
await cloud.getByTestId("cloud-line").waitFor({ timeout: 60000 });
await twin.waitForTimeout(4000);
await twin.addStyleTag({ content: "header{position:static!important}[data-testid=cloud]{margin:0!important}[data-testid=cloud]>div:last-child{display:none!important}[data-testid=cloud-line]{padding-bottom:16px}" });
await take(cloud, "cloud.png");
await browser.close();
