// The app's own paintings as see-through pictures for the slide deck: node scripts/deck-art.mjs [base url] [out dir]
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import path from "node:path";

const base = process.argv[2] ?? "http://localhost:3000";
const out = path.resolve(process.argv[3] ?? "../../submission/deck/img");
mkdirSync(out, { recursive: true });
const SCENE = "svg[aria-label^='A Mithila-style painting']", MOTIF = "svg[viewBox='-90 -90 180 180']";
// name, page, which drawing, and which part of the big painting to keep (all of it when empty)
const PICTURES = [
  ["scene", "/", SCENE, "", 1920, 827], ["art-panel", "/", SCENE, ".art-panel", 900, 900], ["art-sun", "/twin", MOTIF, "", 900, 900],
  ["art-parrot", "/judge", MOTIF, "", 900, 900], ["art-fish", "/ledger", MOTIF, "", 900, 900], ["art-lotus", "/cluster", MOTIF, "", 900, 900],
];
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1000 }, deviceScaleFactor: 2, reducedMotion: "reduce" });
for (const [name, url, which, part, width, height] of PICTURES) {
  await page.goto(base + url, { waitUntil: "load" });
  await page.locator(which).first().waitFor();
  await page.evaluate(({ which, part, width, height }) => {
    const svg = document.querySelector(which);
    if (part) {
      const only = svg.querySelector(part);
      for (const g of [...svg.children]) if (g !== only && g.tagName !== "defs") g.remove();
      only.style.transform = "none";
      const b = only.getBBox();
      svg.setAttribute("viewBox", `${b.x - 12} ${b.y - 12} ${b.width + 24} ${b.height + 24}`);
      svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    }
    document.body.replaceChildren(svg);
    const css = document.createElement("style");
    css.textContent = `html,body{background:transparent!important;margin:0}body::before,body::after{display:none!important}
      svg{position:fixed!important;inset:0 auto auto 0!important;width:${width}px!important;height:${height}px!important;overflow:hidden!important;opacity:1!important}`;
    document.head.append(css);
  }, { which, part, width, height });
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(out, `${name}.png`), omitBackground: true, clip: { x: 0, y: 0, width, height } });
  console.log(name);
}
await browser.close();
