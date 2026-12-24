import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const SCREENS = ["/", "/twin", "/planner", "/phone", "/drive", "/ledger", "/lab", "/trace", "/hisaab", "/mitra", "/cluster", "/passport/P2", "/rollout", "/judge", "/board"];

test.beforeAll(async ({ request }) => {
  await request.post("/api/demo/reset");
});

for (const path of SCREENS) {
  test(`${path} loads without console errors and passes axe @mobile`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(800);
    expect(errors, errors.join("\n")).toEqual([]);
    const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
    const serious = axe.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    expect(serious.map((v) => `${v.id}: ${v.nodes.length} nodes`)).toEqual([]);
  });
}

test("farmer books by missed call; nothing is booked before the yes", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await page.goto("/phone");
  await page.getByRole("button", { name: "Missed call" }).click();
  await expect(page.getByText("Waiting for confirmation")).toBeVisible();
  let f = await (await request.get("/api/farmers/H01")).json();
  expect(f.bookings.length).toBe(0);
  await page.getByRole("group", { name: "Keypad" }).getByRole("button", { name: "1", exact: true }).click();
  await expect(page.getByText("confirmed by farmer")).toBeVisible();
  f = await (await request.get("/api/farmers/H01")).json();
  expect(f.bookings.length).toBe(1);
});

test("farmer can answer by speaking, and Saathi is read aloud", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  // The browser's own recogniser and voices need a microphone and audio, so both are stood in for here.
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    w.spoken = [];
    w.SpeechRecognition = class {
      onresult: ((e: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      start() { setTimeout(() => { this.onresult?.({ results: [[{ transcript: "हाँ" }]] }); this.onend?.(); }, 50); }
      stop() {}
    };
    w.SpeechSynthesisUtterance = class { constructor(public text: string) {} };
    Object.defineProperty(window, "speechSynthesis", { value: {
      getVoices: () => [{ lang: "hi-IN" }], cancel() {}, speak: (u: { text: string }) => (w.spoken as string[]).push(u.text),
      addEventListener() {}, removeEventListener() {},
    } });
  });
  await page.goto("/phone");
  await page.getByRole("button", { name: "Hear Saathi" }).click();
  await page.getByRole("button", { name: "Missed call" }).click();
  await expect(page.getByText("Waiting for confirmation")).toBeVisible();
  await page.getByRole("button", { name: "Speak", exact: true }).click();
  await expect(page.getByText("confirmed by farmer")).toBeVisible();
  const f = await (await request.get("/api/farmers/H01")).json();
  expect(f.bookings.length).toBe(1);
  expect((await page.evaluate(() => (window as unknown as { spoken: string[] }).spoken)).length).toBeGreaterThanOrEqual(2);
});

test("the cloud of the demo day re-plans with reasons and callbacks", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await page.goto("/planner");
  await page.getByRole("button", { name: "Go to the cloud" }).click();
  await expect(page.getByText(/11:[34]\d · plan v?\d+/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/less sun now expected/).first()).toBeVisible();
  // Nobody has paid for this afternoon, so nobody is called; the page offers the day with Ramesh in it.
  const story = page.getByTestId("cloud");
  await expect(story).toContainText("nobody was called");
  await story.getByRole("button", { name: "Play the day with Ramesh in it" }).click();
  await expect(story).toContainText("Saathi called Ramesh Sahni", { timeout: 40_000 });
  await expect(story).toContainText(/moved from \d+:\d+/);
  const cbs = await (await request.get("/api/channels/callbacks")).json();
  expect(cbs.length).toBeGreaterThan(0);
});

test("Saur Mitra app is Hindi first and switches to English @mobile", async ({ page }) => {
  await page.goto("/mitra");
  await expect(page.getByText("सौर मित्र")).toBeVisible();
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByText("Saur Mitra", { exact: true })).toBeVisible();
});

test("cluster shows three pumps and a Pump Passport with a scorecard", async ({ page }) => {
  await page.goto("/cluster");
  await expect(page.getByText("Chakhaji Saur Pump 3 (simulated)")).toBeVisible();
  await page.getByRole("link", { name: "Pump Passport →" }).first().click();
  await expect(page.getByRole("img", { name: /Scorecard \d+ of 100/ })).toBeVisible();
});

test("the operator stops the machine; it stays off until somebody starts it @mobile", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await request.post("/api/demo/run_to", { data: { hhmm: "09:40" } });
  await page.goto("/mitra");
  await page.getByRole("button", { name: "English" }).click();
  await page.getByRole("button", { name: "Stop the machine" }).click();
  await expect(page.getByRole("heading", { name: "The machine is stopped" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Stop the machine" })).toHaveCount(0);
  await request.post("/api/demo/run_to", { data: { hhmm: "10:10" } });
  await expect(page.getByText("STOP", { exact: true })).toBeVisible();
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(axe.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id)).toEqual([]);
  await page.getByRole("button", { name: "Start it again" }).click();
  await expect(page.getByText("Is everybody away from the machine")).toBeVisible();
  await page.getByRole("button", { name: "Yes, start it" }).click();
  await expect(page.getByRole("heading", { name: "The machine is stopped" })).toHaveCount(0);
  await request.post("/api/demo/reset");
});

test("the board for the pump house shows our price and prints on one sheet", async ({ page, request }) => {
  const price = (await (await request.get("/api/numbers")).json()).numbers.price_solar.value as number;
  await page.goto("/board");
  await expect(page.getByText(`₹${price.toFixed(2)}`)).toBeVisible();
  await page.getByLabel("Number for missed calls").fill("06274 000 000");
  await expect(page.getByRole("main")).toContainText("06274 000 000");
  const pdf = await page.pdf({ preferCSSPageSize: true, printBackground: true });
  expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g)).toHaveLength(1);
});

test("Saur Mitra reads the sample soil card and applies it @mobile", async ({ page }) => {
  await page.goto("/mitra");
  await page.getByRole("button", { name: "मिट्टी" }).click();
  await page.getByRole("button", { name: "नमूना कार्ड पढ़ें" }).click();
  await page.getByRole("button", { name: "खेत पर लागू करें" }).click();
  await expect(page.getByRole("status")).toContainText("72 mm");
});

test("rollout matches the published proof and reacts to a site with no machine", async ({ page, request }) => {
  const money = (await (await request.get("/api/proof")).json()).money;
  await page.goto("/rollout");
  const years = async () => parseFloat(await page.getByTestId("payback").innerText());
  // The page opens with fewer buyers and says so beside the number, with the published figure for all of them.
  await expect(page.getByTestId("buyers")).toContainText(`With all of them, as in Proof: ${money.payback[0].years} years`);
  await page.getByRole("slider", { name: /Buyers, against the simulated village/ }).fill("100");
  // Same inputs as the yearly comparison: our price, every buyer of the simulated village, an owner who runs it.
  const [without, withPipe] = money.payback.map((r: { years: number }) => r.years);
  await expect.poll(async () => Math.abs((await years()) - without)).toBeLessThan(0.06);
  await page.getByRole("checkbox", { name: /buried pipe/ }).check();
  await expect.poll(async () => Math.abs((await years()) - withPipe)).toBeLessThan(0.06);
  await expect(page.getByText("Where the buried pipe is already there")).toBeVisible();
  const before = await years();
  await page.getByRole("checkbox", { name: /three-phase/ }).uncheck();
  await expect(page.getByText("plan on water only")).toBeVisible();
  expect(await years()).toBeGreaterThan(before);
});

test("Pump Doctor names the cause of each fault", async ({ page }) => {
  await page.goto("/drive#doctor");
  for (const [btn, text] of [["Dust builds up", "Wash them"], ["Bearing wears", "bearing"], ["Water drops", "getting deeper"], ["Nothing wrong", "when it was new"]]) {
    await page.getByRole("button", { name: btn }).click();
    await expect(page.getByRole("status").filter({ hasText: text })).toBeVisible();
  }
});

test("one drive switches from pump to mill in order, and a stuck contactor stops it", async ({ page }) => {
  await page.goto("/drive#changeover");
  const panel = page.locator("#changeover");
  await panel.getByRole("button", { name: "Switch to flour mill" }).click();
  await expect(panel.getByText("On the drive now: Flour mill")).toBeVisible({ timeout: 15000 });
  await expect(panel.getByText(/CNFS = 2: configuration 1/)).toBeVisible();
  await expect(panel.getByText(/never fed from the drive output|not on the drive at all/)).toBeVisible();
  await panel.getByRole("combobox").selectOption("stuck_closed");
  await panel.getByRole("button", { name: "Switch to chaff cutter" }).click();
  await expect(panel.getByRole("alert")).toContainText("stuck closed", { timeout: 15000 });
  await page.locator("#retrofit summary").click();
  await expect(page.locator("#retrofit").getByRole("table")).toContainText("Edge kit");
});

test("the 90-second tour quotes the canonical numbers", async ({ page, request }) => {
  const n = (await (await request.get("/api/numbers")).json()).numbers;
  await page.goto("/judge");
  await expect(page.getByRole("heading", { name: "Four stops, 90 seconds" })).toBeVisible();
  await expect(page.getByTestId("compare")).toContainText(n.price_solar.text.split("/")[0]);
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /tour|village|phone|drive|Proof/ })).toHaveCount(5);
});

test("the tour leads through four pages; what it says to press is there @mobile", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  const phone = page.viewportSize()!.width < 768;
  const bar = page.getByRole("complementary", { name: "Guided tour" });
  await page.goto("/judge");
  await expect(bar).toHaveCount(0);
  await page.getByRole("link", { name: "Start the tour" }).or(page.getByRole("button", { name: "Start the tour" })).click();
  await expect(bar).toContainText("1 of 4");
  await page.getByRole("button", { name: "Missed call" }).click();
  await page.getByRole("group", { name: "Keypad" }).getByRole("button", { name: "1", exact: true }).click();
  await page.getByRole("button", { name: /^Pay ₹/ }).click();
  await expect(page.getByText("Unlock code")).toBeVisible();
  await bar.getByRole("link", { name: "Next: Village" }).click();
  await expect(page.getByRole("heading", { name: "Today in the village" })).toBeVisible();
  if (phone) await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("button", { name: "Go to the cloud" }).filter({ visible: true }).click();
  await expect(page.getByTestId("cloud")).toContainText("Saathi called Ramesh Sahni", { timeout: 40_000 });
  await bar.getByRole("link", { name: "Next: Altivar drive" }).click();
  await page.locator("#changeover").getByRole("button", { name: "Switch to flour mill" }).click();
  await expect(page.locator("#changeover")).toContainText(/Switched in \d+ seconds/, { timeout: 15_000 });
  await bar.getByRole("link", { name: "Next: Proof" }).click();
  await expect(page.getByTestId("compare")).toBeVisible();
  await expect(page.getByTestId("same-machines")).toBeVisible();
  await bar.getByRole("link", { name: "Done. Five questions" }).click();
  await expect(page.locator("#questions")).toBeInViewport();
  await expect(bar).toHaveCount(0);
  await request.post("/api/demo/reset");
});

test("the phone menu opens, closes with Esc and leads to every page @mobile", async ({ page }) => {
  test.skip(page.viewportSize()!.width >= 768, "phones only");
  await page.goto("/lab");
  const menu = page.getByRole("dialog", { name: "Menu" });
  await page.getByRole("button", { name: "Menu" }).click();
  await expect(menu.getByRole("navigation").getByRole("link")).toHaveCount(12);
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await page.getByRole("button", { name: "Menu" }).click();
  await menu.getByRole("link", { name: "Three pumps" }).click();
  await expect(page.getByRole("heading", { name: "Three pumps" })).toBeVisible();
  await expect(menu).toBeHidden();
});

test("a changed receipt is found and named, and can be put back", async ({ page, request }) => {
  await request.post("/api/ledger/restore");
  await page.goto("/ledger");
  await page.getByRole("button", { name: "Check every receipt" }).click();
  await expect(page.getByTestId("verify")).toContainText("receipts are as they were written", { timeout: 20_000 });
  const cheat = page.getByTestId("cheat");
  const id = await cheat.getByRole("combobox", { name: "Receipt" }).inputValue();
  await cheat.getByRole("button", { name: "Change it" }).click();
  await expect(cheat.getByRole("status")).toContainText(`${id} now says`);
  await page.getByRole("button", { name: "Check every receipt" }).click();
  await expect(page.getByTestId("verify")).toContainText(id, { timeout: 20_000 });
  await expect(page.getByTestId("verify")).toContainText("was written as");
  await cheat.getByRole("button", { name: "Undo" }).click();
  await expect(cheat.getByRole("status")).toContainText("undone");
  await page.getByRole("button", { name: "Check every receipt" }).click();
  await expect(page.getByTestId("verify")).toContainText("receipts are as they were written", { timeout: 20_000 });
});

test("the accounts answer in a sentence, also for a month without water", async ({ page }) => {
  await page.goto("/hisaab");
  const ask = page.getByRole("textbox", { name: "Question about the ledger" });
  await expect(page.getByText(/[\d,]+ litres of diesel not burned/)).toBeVisible();
  await ask.fill("How much diesel did we avoid in July 2023?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("No solar water was given in July 2023")).toBeVisible();
});

test("the live link opens on a running day", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await page.goto("/twin?live=1");
  await expect(page.getByText(/Water is going to|flour mill|charging battery packs/).first()).toBeVisible({ timeout: 40_000 });
  await request.post("/api/demo/reset");
});

// The page has to stay a page when the server is away, slow or sends nonsense.
for (const path of SCREENS) {
  test(`${path} survives a server that is down`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/api/**", (r) => r.abort());
    await page.goto(path);
    await page.waitForTimeout(1500);
    expect(errors, errors.join("\n")).toEqual([]);
    await expect(page.getByRole("heading").first()).toBeVisible();
    await expect(page.getByText("could not be drawn")).toHaveCount(0);
    await expect(page.getByText(/not answering/).first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  });
  test(`${path} survives answers with nothing in them`, async ({ page }) => {
    await page.route("**/api/**", (r) => (r.request().url().includes("/api/events?") ? r.abort() : r.fulfill({ json: {} })));
    await page.goto(path);
    await page.waitForTimeout(1200);
    await expect(page.getByRole("heading").first()).toBeVisible();
  });
}

test("every button on every page can be pressed twice", async ({ page, request }) => {
  test.setTimeout(420_000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`${page.url()}: ${e.message}`));
  for (const path of SCREENS) {
    await page.goto(path);
    await page.waitForTimeout(700);
    const n = await page.locator("main button:visible, header button:visible").count();
    for (let i = 0; i < Math.min(n, 40); i++) {
      const b = page.locator("main button:visible, header button:visible").nth(i);
      if (!(await b.isEnabled({ timeout: 500 }).catch(() => false))) continue;
      await b.click({ timeout: 1500, clickCount: 2, noWaitAfter: true }).catch(() => {}); // covered by a panel the last click opened
      if (new URL(page.url()).pathname !== path) await page.goto(path);
    }
    await expect(page.getByText("could not be drawn")).toHaveCount(0);
  }
  await request.post("/api/demo/reset");
  expect(errors, errors.join("\n")).toEqual([]);
});

test.describe("reduced motion", () => {
  test.use({ reducedMotion: "reduce" });
  test("story shows its content without animation", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Ride-sharing for solar pumps." })).toBeVisible();
    await expect(page.getByRole("img", { name: /The plan at/ })).toBeAttached({ timeout: 15_000 });
  });
});

test("the home page shows today's real sky, and does without it when it is missing @mobile", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("today")).toContainText(/\d+ of the last \d+ days/, { timeout: 20_000 });
  await page.route("**/api/today", (r) => r.fulfill({ status: 404, json: { detail: "not here yet" } }));
  await page.reload();
  await expect(page.locator("#t-proof")).toBeVisible();
  await expect(page.getByTestId("today")).toHaveCount(0);
  await expect(page.getByText(/saved copy|cannot be reached/i)).toHaveCount(0);
});

test("a link into a page lands on its target, also when the data above it comes late @mobile", async ({ page }) => {
  await page.route("**/api/**", async (route) => {
    await new Promise((r) => setTimeout(r, 400));
    await route.continue();
  });
  for (const link of ["/judge#questions", "/lab#first-pump", "/lab#limits", "/drive#changeover", "/drive#retrofit", "/drive#doctor"]) {
    await page.goto(link);
    await page.waitForTimeout(1800);
    const { top, height, end } = await page.evaluate((id) => ({
      top: document.getElementById(id)?.getBoundingClientRect().top ?? -1, height: innerHeight,
      end: scrollY + innerHeight >= document.documentElement.scrollHeight - 2,
    }), link.split("#")[1]);
    expect(top, link).toBeGreaterThanOrEqual(0);
    expect(top, link).toBeLessThan(end ? height : height / 2);
  }
});
