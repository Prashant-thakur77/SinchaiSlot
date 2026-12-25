// The board for the pump house as it comes out of the printer: node scripts/board-shot.mjs [base url] [out.png]
import { chromium } from "playwright";
import path from "node:path";

const base = process.argv[2] ?? "http://localhost:3000";
const out = path.resolve(process.argv[3] ?? "../../docs/img/pump-board.png");
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 794, height: 600 }, deviceScaleFactor: 1.4 });
await page.goto(`${base}/board`, { waitUntil: "load" });
await page.emulateMedia({ media: "print" });
await page.addStyleTag({ content: "nextjs-portal{display:none}" });
await page.waitForTimeout(1500);
await page.screenshot({ path: out, fullPage: true });
await browser.close();
