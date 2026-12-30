import AxeBuilder from "@axe-core/playwright";
import { expect, type Locator, type Page, test } from "@playwright/test";

const SCREENS = ["/", "/twin", "/planner", "/phone", "/drive", "/ledger", "/lab", "/trace", "/hisaab", "/mitra", "/cluster", "/passport/P2", "/rollout", "/judge", "/board", "/bench"];

test.beforeAll(async ({ request }) => {
  await request.post("/api/demo/reset");
});

for (const path of SCREENS) {
  test(`${path} loads without console errors and passes axe @mobile`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    await page.goto(path);
    if (path === "/bench") await page.waitForTimeout(3000); // it asks for news of the pump all the time, so its network is never idle
    else await page.waitForLoadState("networkidle");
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

test("after each press the English and the next button are in view above the tour bar", async ({ page, request }) => {
  for (const [width, height] of [[1920, 1080], [1440, 900], [1366, 768], [390, 844], [360, 640]]) {
    const size = `${width}x${height}`;
    await request.post("/api/demo/reset");
    await page.setViewportSize({ width, height });
    await page.goto("/phone");
    await page.evaluate(() => sessionStorage.setItem("tour", "1")); // the stop with the yes
    await page.reload();
    await expect(page.getByRole("complementary", { name: "Guided tour" })).toBeVisible();
    const inView = async (what: Locator, name: string) => {
      await expect(what).toBeVisible();
      await expect.poll(async () => {
        const box = await what.boundingBox();
        const [top, bottom] = await page.evaluate(() => [document.querySelector("header")!.getBoundingClientRect().bottom, document.querySelector("[data-tour]")!.getBoundingClientRect().top]);
        return !!box && box.y >= top && box.y + box.height <= bottom;
      }, { message: `${name} at ${size}`, timeout: 6_000 }).toBe(true);
    };
    const talk = page.getByTestId("talk");
    const one = page.getByRole("group", { name: "Keypad" }).getByRole("button", { name: "1", exact: true });
    await page.getByRole("button", { name: "Missed call" }).click();
    await inView(talk.getByText(/Press 1 for yes/), "the offer in English");
    await inView(one, "key 1");
    await one.click();
    await inView(talk.getByText(/Booked\. Booking/), "the answer in English");
    const pay = page.getByRole("button", { name: /^Pay ₹/ });
    await inView(pay, "Pay");
    await pay.click();
    await inView(page.getByText("Unlock code"), "the unlock code");
  }
  await request.post("/api/demo/reset");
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
  await request.post("/api/demo/run_to", { data: { hhmm: "11:40" } });
  await page.goto("/planner");
  await expect(page.getByText(/11:[34]\d · plan \d+/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/less sun now expected/).first()).toBeVisible();
  // Nobody has paid for this afternoon, so nobody is called; the page offers the day with Ramesh in it.
  const story = page.getByTestId("cloud");
  await expect(story).toContainText("nobody was called", { timeout: 15_000 });
  await story.getByRole("button", { name: "Play the day with Ramesh in it" }).click();
  await expect(story).toContainText(/Ramesh: booked for .* a cloud has come: now until \d+:\d\d [ap]m/, { timeout: 40_000 });
  await story.getByText("What Saathi said").click();
  await expect(story).toContainText(/Your (water|new water)/);
  const cbs = await (await request.get("/api/channels/callbacks")).json();
  expect(cbs.length).toBeGreaterThan(0);
});

test("the sky of the plan is empty until somebody places a cloud on it", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await page.goto("/planner");
  await expect(page.getByRole("heading", { name: "The sun this plan expects" })).toBeVisible();
  await expect(page.getByText(/−\d+% sun/)).toHaveCount(0);
  await page.getByRole("combobox", { name: "From" }).selectOption("12:00");
  await expect(page.getByText("12:00–15:00 · −50% sun")).toBeVisible();
});

test("the cloud always has a farmer to call: Ramesh books and pays if he had not", async ({ page, request }) => {
  await page.goto("/twin");
  for (const paidOnly of [false, true]) {
    await request.post("/api/demo/reset");
    if (paidOnly) {
      const call = await (await request.post("/api/channels/ivr/missed_call", { data: { farmer_id: "H01" } })).json();
      await request.post("/api/channels/ivr/say", { data: { session_id: call.session_id, dtmf: "1" } });
    }
    await page.reload();
    await expect(page.getByText("06:00").filter({ visible: true }).first()).toBeVisible();
    await page.getByRole("banner").getByRole("button", { name: "Go to the cloud" }).click();
    await expect(page.getByRole("banner").getByRole("status")).toContainText(paidOnly ? "had booked but not paid, so we paid for him" : "had not booked yet, so we booked and paid for him", { timeout: 20_000 });
    await expect(page.getByTestId("cloud-line")).toContainText("a cloud has come: now until", { timeout: 40_000 });
    const mine = (await (await request.get("/api/farmers/H01")).json()).bookings;
    expect(mine).toHaveLength(1);
  }
  await request.post("/api/demo/reset");
});

test("the cloud plays as a scene and ends on the phone with the new time @mobile", async ({ page, request }) => {
  const small = page.viewportSize()!.width < 768;
  await request.post("/api/demo/reset");
  await page.goto("/twin");
  if (small) await page.getByRole("button", { name: "Menu" }).click();
  await (small ? page.getByRole("dialog", { name: "Menu" }) : page.getByRole("banner")).getByRole("button", { name: "Go to the cloud" }).click();
  const scene = page.getByTestId("cloud");
  await expect(scene.locator("[data-done=false]")).toBeVisible({ timeout: 40_000 });
  await expect(scene.locator("[data-done=true]")).toBeVisible({ timeout: 15_000 });
  const until = (await page.getByTestId("cloud-line").innerText()).match(/now until (\d+:\d\d [ap]m)/)![1];
  await expect(scene.locator("svg text").filter({ hasText: until })).toBeInViewport();
  await expect(scene).toBeInViewport({ ratio: 0.9 });
  await scene.getByRole("button", { name: "Watch again" }).click();
  await expect(scene.locator("[data-done=false]")).toBeVisible();
  await request.post("/api/demo/reset");
});

test("the operator app is Hindi first and switches to English @mobile", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await page.goto("/mitra");
  await expect(page.getByText("ऑपरेटर · पंप P1")).toBeVisible();
  // State and names in Hindi, the chosen tab filled, a word where there is nothing, and a way back.
  await expect(page.getByTestId("machine")).toHaveText(/तैयार|चल रही है|रुकी है/);
  await expect(page.getByText("किरण कुमारी").first()).toBeVisible();
  await page.getByRole("button", { name: "अलर्ट" }).click();
  await expect(page.getByRole("button", { name: "अलर्ट" })).toHaveCSS("background-color", "rgb(235, 166, 58)");
  await expect(page.getByText("कोई शिकायत नहीं")).toBeVisible();
  await expect(page.getByRole("link", { name: "साइट पर वापस" })).toHaveAttribute("href", "/twin");
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByText("Operator · Pump P1")).toBeVisible();
});

test("the three pumps page is calm, says once that it is simulated, and shows three pumps and a Pump Passport with a scorecard", async ({ page }) => {
  await page.goto("/cluster");
  await expect(page.getByRole("heading", { name: "Chakhaji solar pump 3" })).toBeVisible();
  // One label says once that the pumps are made up; the page does not repeat it beside every number.
  await expect(page.getByText("simulated", { exact: true })).toHaveCount(1);
  await page.getByRole("link", { name: "Pump Passport" }).first().click();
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
  await expect(page.getByTestId("machine")).toHaveText("Stopped");
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(axe.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id)).toEqual([]);
  await page.getByRole("button", { name: "Start it again" }).click();
  await expect(page.getByText("Is everybody away from the machine")).toBeVisible();
  await page.getByRole("button", { name: "Yes, start it" }).click();
  await expect(page.getByRole("heading", { name: "The machine is stopped" })).toHaveCount(0);
  await request.post("/api/demo/reset");
});

test("the board for the pump house shows our price for a kattha too and prints on one sheet", async ({ page, request }) => {
  const price = (await (await request.get("/api/numbers")).json()).numbers.price_solar.value as number;
  const c = await (await request.get("/api/constants")).json();
  const kattha = Math.round((price * c.buyer_depth_mm.value * 10) / c.katha_per_ha.value);
  await page.goto("/board");
  await expect(page.getByText(`₹${price.toFixed(2)}`)).toBeVisible();
  await expect(page.getByText(`₹${kattha}`, { exact: true })).toBeVisible();
  // It says for which kattha the price holds, and takes the local one. The water is not for drinking, in both languages.
  await expect(page.getByTestId("per-ha")).toContainText(String(c.katha_per_ha.value));
  await page.getByLabel("Kattha in a hectare here").fill("80");
  await expect(page.getByText(`₹${Math.round((price * c.buyer_depth_mm.value * 10) / 80)}`, { exact: true })).toBeVisible();
  await expect(page.getByTestId("per-ha")).toContainText("80");
  await expect(page.getByTestId("not-for-drinking")).toHaveText("यह पानी पीने के लिए नहीं है। This water is not for drinking.");
  await page.getByLabel("Number for missed calls").fill("06274 000 000");
  await expect(page.getByRole("main")).toContainText("06274 000 000");
  const pdf = await page.pdf({ preferCSSPageSize: true, printBackground: true });
  expect(pdf.toString("latin1").match(/\/Type\s*\/Page\b/g)).toHaveLength(1);
});

test("the home page ends with the board on the pump house wall @mobile", async ({ page }) => {
  await page.goto("/");
  const wall = page.locator("#board");
  await wall.scrollIntoViewIfNeeded();
  await expect(wall.getByText("सोलर पंप का पानी")).toBeVisible();
  await expect(wall.getByText(/^₹\d+\.\d\d$/)).toBeVisible();
  await wall.getByRole("link", { name: "Read the board and print it" }).click();
  await expect(page.getByRole("button", { name: "Print" })).toBeVisible();
});

test("the search box finds a page, keeps the Tab key inside and closes", async ({ page }) => {
  await page.goto("/lab");
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
  const box = page.getByRole("dialog", { name: "Go to a page" });
  await expect(async () => { await page.keyboard.press("Control+k"); await expect(box).toBeVisible({ timeout: 800 }); }).toPass();
  for (let i = 0; i < 20; i++) await page.keyboard.press("Tab");
  expect(await box.evaluate((e) => e.contains(document.activeElement))).toBe(true);
  await box.getByRole("textbox", { name: "Search pages" }).fill("board");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/board/);
});

test("the operator reads why a machine waits when nothing is broken @mobile", async ({ page }) => {
  await page.route("**/api/drive", async (route) => {
    const r = await route.fetch();
    await route.fulfill({ json: { ...(await r.json()), note: { what: "pump_low_sun", until: "16:20" } } });
  });
  await page.goto("/mitra");
  await page.getByRole("button", { name: /अलर्ट/ }).click();
  await expect(page.getByText("पंप 16:20 तक रुका है")).toBeVisible();
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByText("The pump rests until 16:20 and then tries again by itself.")).toBeVisible();
});

test("the operator app reads the sample soil card and applies it @mobile", async ({ page }) => {
  await page.goto("/mitra");
  await page.getByRole("button", { name: "मिट्टी" }).click();
  await page.getByRole("button", { name: "नमूना कार्ड पढ़ें" }).click();
  await page.getByRole("button", { name: "खेत पर लागू करें" }).click();
  await expect(page.getByRole("status")).toContainText("72 mm");
});

test("rollout matches the published proof and reacts to a site with no machine", async ({ page, request }) => {
  const { money, policies } = await (await request.get("/api/proof")).json();
  await page.goto("/rollout");
  const years = async () => parseFloat(await page.getByTestId("payback").innerText());
  // Same inputs as the yearly comparison: our price, every buyer of the simulated village, an owner who runs it.
  const paid = (key: string) => money.payback.find((r: { key: string }) => r.key === key).years as number;
  const [without, withPipe] = [paid("first"), paid("first_piped")];
  await expect.poll(async () => Math.abs((await years()) - without)).toBeLessThan(0.06);
  const litres = Math.round(policies.D.diesel_l_avoided.p50 / 10) * 10;
  await expect(page.getByText(`${litres.toLocaleString("en-IN")} L`, { exact: true })).toBeVisible();
  // Beside it stands what fewer buyers would do to it, and the slider agrees.
  await expect(page.getByTestId("buyers")).toContainText("with 70% of them it is");
  const buyers = page.getByRole("slider", { name: /Buyers, against the simulated village/ });
  await buyers.fill("0.7");
  const at = (who: string) => money.slow_start.find((r: { buyers: string }) => r.buyers === who).owner_years as number;
  await expect.poll(async () => Math.abs((await years()) - at("70% of the buyers"))).toBeLessThan(0.1); // the calculator and the published table say the same
  expect(at("70% of the buyers")).toBeGreaterThan(without);
  await expect(page.getByTestId("buyers")).toContainText(`With all of them, as in Proof: ${without} years`);
  await buyers.fill("1");
  await page.getByRole("checkbox", { name: /buried pipe/ }).check();
  await expect.poll(async () => Math.abs((await years()) - withPipe)).toBeLessThan(0.06);
  await expect(page.getByText("Where the buried pipe is already there")).toBeVisible();
  await page.getByRole("checkbox", { name: /buried pipe/ }).uncheck();
  // Where buyers have a farm line the good news is not the headline any more.
  await page.getByRole("checkbox", { name: /farm power line/ }).check();
  await expect(page.getByTestId("not-here")).toHaveText("Do not start here.");
  await page.getByRole("checkbox", { name: /farm power line/ }).uncheck();
  await expect(page.getByTestId("not-here")).toHaveCount(0);
  await page.getByRole("checkbox", { name: /buried pipe/ }).check();
  // The full kit brings the mill, and with it the question whether anybody will use one.
  await expect(page.getByRole("checkbox", { name: /three-phase/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Both steps at once" }).click();
  await expect.poll(async () => Math.abs((await years()) - paid("piped"))).toBeLessThan(0.06);
  const before = await years();
  await page.getByRole("checkbox", { name: /three-phase/ }).uncheck();
  await expect(page.getByText("plan on water only")).toBeVisible();
  expect(await years()).toBeGreaterThan(before);
});

test("a loss is called a loss, and a hired operator stands on both sides of the comparison", async ({ page, request }) => {
  const { money, policies } = await (await request.get("/api/proof")).json();
  const near = (x: number) => `₹${(Math.round(x / 100) * 100).toLocaleString("en-IN")}`;
  await page.goto("/rollout");
  await page.getByRole("button", { name: "Sells water by the hour" }).click();
  const main = page.getByRole("main");
  await expect(main).toContainText(`keeps about ${near(money.hourly_seller_cash_rs)} a year`);
  await expect(main).toContainText(/which is ₹[\d,]+ less/);
  await expect(main).not.toContainText("gain is small");
  await expect(page.getByTestId("payback")).toHaveText("never");
  await page.getByRole("button", { name: "A hired operator" }).click();
  await expect(main).toContainText(`keeps about ${near(policies.B.hired_operator_cash_rs.p50)} a year`);
  // The calculator and the published table agree, with fewer buyers and an operator as well; the price of the kit is rounded on the page.
  await page.getByRole("button", { name: "Waters the owner's land" }).click();
  for (const [share, who] of [["0.7", "70% of the buyers"], ["0.5", "half of the buyers"]]) {
    await page.getByRole("slider", { name: /Buyers, against the simulated village/ }).fill(share);
    const paid = money.slow_start.find((r: { buyers: string }) => r.buyers === who).hired_years as number;
    await expect.poll(async () => Math.abs(parseFloat(await page.getByTestId("payback").innerText()) - paid)).toBeLessThanOrEqual(0.101);
  }
});

test("what a group can do with its pump stands in one table, the ways that beat us included", async ({ page, request }) => {
  const { numbers } = await (await request.get("/api/numbers")).json();
  await page.goto("/lab#cost");
  const table = page.getByTestId("choices");
  await expect(table).toBeVisible();
  for (const r of numbers.group_choices.rows) await expect(table).toContainText(r.what);
  await expect(table).toContainText("₹50,000");
  await expect(page.getByTestId("compare")).toContainText("of equipment");
});

test("the fault finder names the cause of each slow fault", async ({ page }) => {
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
  await expect(panel.getByText(/CNFS = 2: setup 1/)).toBeVisible();
  await expect(panel.getByText(/never fed from the drive output|not on the drive at all/)).toBeVisible();
  await panel.getByRole("combobox").selectOption("stuck_closed");
  await panel.getByRole("button", { name: "Switch to chaff cutter" }).click();
  await expect(panel.getByRole("alert")).toContainText("K2 stuck closed", { timeout: 15000 });
  await expect(panel.getByRole("img", { name: /Stuck closed: K2/ })).toBeVisible();
  await page.locator("#retrofit summary").click();
  await expect(page.locator("#retrofit").getByRole("table")).toContainText("another maker's drive");
});

test("on a phone the names under the switches stand above the tour bar after a switch @mobile", async ({ page }) => {
  test.skip(page.viewportSize()!.width >= 768, "phones only");
  await page.addInitScript(() => sessionStorage.setItem("tour", "2"));
  await page.goto("/drive#changeover");
  const panel = page.locator("#changeover");
  await panel.getByRole("button", { name: "Switch to flour mill" }).click();
  await expect(panel.getByText(/Switched in \d+ seconds/)).toBeInViewport({ timeout: 15_000 });
  const name = (await panel.locator("svg text", { hasText: "Chaff cutter" }).filter({ visible: true }).boundingBox())!;
  const bar = (await page.getByRole("complementary", { name: "Guided tour" }).boundingBox())!;
  expect(name.y + name.height).toBeLessThan(bar.y);
});

test("each step stands there in words, with who said yes", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  const call = await (await request.post("/api/channels/ivr/missed_call", { data: { farmer_id: "H01" } })).json();
  await request.post("/api/channels/ivr/say", { data: { session_id: call.session_id, text: null, dtmf: "1" } });
  await page.goto("/trace");
  await page.getByRole("button", { name: "Saathi, on the phone", exact: true }).click();
  const steps = page.getByRole("list", { name: "Steps" });
  await expect(steps).toContainText("Booked the hours");
  await expect(steps).toContainText("Done after a yes");
  await expect(page.getByText("book_slot")).toBeHidden(); // the raw record stays folded
  await page.getByRole("button", { name: "Saathi calls back" }).first().click();
  await expect(steps).toContainText("Book the hoursWaits for a yes");
  await request.post("/api/demo/reset");
});

test("the 90-second tour quotes the canonical numbers", async ({ page, request }) => {
  const n = (await (await request.get("/api/numbers")).json()).numbers;
  await page.goto("/judge");
  await expect(page.getByRole("heading", { name: /^Four stops, 90 seconds/ })).toBeVisible();
  await expect(page.getByText(n.first_kit.text)).toBeVisible();
  await expect(page.getByText(n.slow_start.text)).toBeVisible();
  await expect(page.getByTestId("compare")).toHaveCount(0); // the table stands on the home page and in Proof
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /tour|village|phone|drive|Proof/ })).toHaveCount(5);
});

test("the tour goes from a no to a yes, the cloud and the own phone; what it says to press is in view @mobile", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  const phone = page.viewportSize()!.width < 768;
  const bar = page.getByRole("complementary", { name: "Guided tour" });
  const inView = async (what: Locator) => expect.poll(async () => {
    const box = await what.boundingBox();
    const [top, bottom] = await page.evaluate(() => [document.querySelector("header")!.getBoundingClientRect().bottom, document.querySelector("[data-tour]")!.getBoundingClientRect().top]);
    return !!box && box.y >= top - 1 && box.y + box.height <= bottom + 1;
  }, { timeout: 8_000 }).toBe(true);
  if (phone) await page.setViewportSize({ width: 360, height: 640 });
  await page.goto("/judge");
  await expect(bar).toHaveCount(0);
  await page.getByRole("link", { name: "Start the tour" }).click();
  await expect(bar).toContainText("1 of 4");
  const no = page.getByRole("button", { name: /^Ring as .+, who hears no$/ });
  await expect(bar).toContainText(await no.innerText());
  await expect(bar.getByText(/says no at once/)).toBeVisible();
  await inView(no);
  await no.click();
  await expect(page.getByTestId("talk")).toContainText("the solar pump cannot fill");
  await bar.getByRole("link", { name: "Next: A yes" }).click();
  const call = page.getByRole("button", { name: "Missed call" });
  await expect(page.getByRole("combobox", { name: "Farmer" })).toHaveValue("H01");
  await inView(call);
  await call.click();
  await page.getByRole("group", { name: "Keypad" }).getByRole("button", { name: "1", exact: true }).click();
  await page.getByRole("button", { name: /^Pay ₹/ }).click();
  await expect(page.getByText("Unlock code")).toBeVisible();
  await bar.getByRole("link", { name: "Next: The cloud" }).click();
  await expect(page.getByRole("heading", { name: "Today in the village" })).toBeVisible();
  const cloud = page.getByRole("main").getByRole("button", { name: "Go to the cloud" }).first();
  await inView(cloud);
  await cloud.click();
  await expect(page.getByTestId("cloud-line")).toContainText("a cloud has come: now until", { timeout: 40_000 });
  await bar.getByRole("link", { name: "Next: Your own phone" }).click();
  await inView(phone ? page.getByRole("link", { name: "Use this phone" }) : page.getByRole("button", { name: "Show the code" }));
  await bar.getByRole("link", { name: "Done. What next?" }).click();
  for (const [name, href] of [["For engineers", "/drive#changeover"], ["The numbers", "/lab"], ["The receipts", "/ledger"]]) await expect(page.locator("#more").getByRole("link", { name })).toHaveAttribute("href", href);
  await expect(page.locator("#more")).toBeInViewport();
  await expect(bar).toHaveCount(0);
  await request.post("/api/demo/reset");
});

test("the proof opens with three findings, marks the row that explains them, and folds the rest", async ({ page, request }) => {
  await page.goto("/lab");
  await expect(page.getByTestId("compare")).toBeVisible();
  const same = page.getByTestId("same-machines");
  await expect(same.getByRole("columnheader")).toHaveText(["Sold by the hour", /whoever asks first/, /in a notebook/, "SinchaiSlot"]);
  await expect(same.locator("[data-marked]")).toHaveCount(1);
  await expect(same.locator("[data-marked]")).toContainText("Fields left half watered");
  await expect(page.getByTestId("buyers-coming")).toBeHidden();
  await page.locator("#cost > summary").click();
  await expect(page.getByTestId("buyers-coming").getByRole("row")).toHaveCount(1 + (await (await request.get("/api/proof")).json()).money.slow_start.length);
});

test("the phone menu opens, closes with Esc and leads to every page @mobile", async ({ page }) => {
  test.skip(page.viewportSize()!.width >= 768, "phones only");
  await page.goto("/lab");
  const menu = page.getByRole("dialog", { name: "Menu" });
  await page.getByRole("button", { name: "Menu" }).click();
  await expect(menu.getByRole("navigation").getByRole("link")).toHaveCount(14);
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
  const ask = page.getByRole("textbox", { name: "Question about the accounts" });
  await expect(page.getByText(/[\d,]+ litres of diesel not burned/)).toBeVisible();
  await ask.fill("How much diesel did we avoid in July 2023?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("No solar water was given in July 2023")).toBeVisible();
});

test("one booking is one line of times, from the first one to the end it has now @mobile", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  const call = await (await request.post("/api/channels/ivr/missed_call", { data: { farmer_id: "H01" } })).json();
  await request.post("/api/channels/ivr/say", { data: { session_id: call.session_id, text: null, dtmf: "1" } });
  const his = async () => ((await (await request.get("/api/bookings")).json()) as { id: string; farmer_id: string; times: { end: string }[] }[]).find((b) => b.farmer_id === "H01")!;
  await request.post("/api/tools/record_payment", { data: { args: { booking_id: (await his()).id, method: "upi", farmer_id: "H01" }, confirm: true } });
  await page.goto("/phone");
  await expect(page.getByTestId("times")).toHaveText(/^Ramesh: Booked \d+:\d\d am to \d+:\d\d pm\.$/);
  await request.post("/api/demo/run_to", { data: { hhmm: "11:40" } });
  await page.reload();
  await expect(page.getByTestId("times")).toHaveText(/^Ramesh: Booked \d+:\d\d am, called forward to \d+:\d\d am, now until \d+:\d\d pm\.$/);
  // "Still planned" on the village page is what is ahead, not the plan of the whole day.
  const st = (await (await request.get("/api/state")).json()) as { summary: { water_m3_p50: number } };
  await page.goto("/twin");
  const ahead = page.getByRole("region", { name: "Today in numbers" }).getByText("Still planned today").locator("..");
  await expect(ahead).toContainText(/[1-9]\d* ?m³/);
  expect(parseInt((await ahead.innerText()).match(/(\d+)\s*m³/)![1])).toBeLessThan(st.summary.water_m3_p50 / 2);
  await request.post("/api/demo/reset");
});

test("a complaint about the operator reaches the owner on the accounts page, not the operator", async ({ page }) => {
  await page.route("**/api/issues?owner=1", (r) => r.fulfill({ json: [{ id: 1, farmer_id: "H01", kind: "overcharge", note: "He asked for more than the receipt says", status: "open", at: "2024-02-24T10:15:00" }] }));
  await page.goto("/hisaab");
  const owner = page.getByRole("region", { name: "Complaints for the owner" });
  await expect(owner).toContainText("Ramesh Sahni");
  await expect(owner).toContainText("more than the receipt says");
});

test("receipts name the farmer, say why the village is smaller, and the claim reads as a sentence", async ({ page, request }) => {
  const people = (await (await request.get("/api/village")).json()).farmers as { id: string; name: string }[];
  const row = (await (await request.get("/api/ledger?limit=1&kind=water")).json()).rows[0];
  await page.goto("/ledger");
  await expect(page.getByRole("article", { name: `Receipt ${row.receipt_id}` })).toContainText(people.find((f) => f.id === row.farmer_ref)!.name);
  await expect(page.getByTestId("smaller")).toContainText("households at a pump");
  await page.getByRole("button", { name: "Build claim" }).click();
  const claim = page.getByRole("region", { name: "A claim for a funder" });
  await expect(claim).toContainText("(not a registered carbon credit). Simulated village on real weather. Water counted by the water meter");
  expect(await claim.innerText()).not.toMatch(/\.\./);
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
    // The board is a sheet of paper: it needs no server and says nothing about one.
    await expect(path === "/board" ? page.getByText("₹4.00").first() : page.getByText(/not answering|सर्वर जवाब नहीं दे रहा/).first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  });
  test(`${path} survives answers with nothing in them`, async ({ page }) => {
    await page.route("**/api/**", (r) => (r.request().url().includes("/api/events?") ? r.abort() : r.fulfill({ json: {} })));
    await page.goto(path);
    await page.waitForTimeout(1200);
    await expect(page.getByRole("heading").first()).toBeVisible();
  });
}

test("with the server away every page shows its saved answers and says so", async ({ page }) => {
  await page.route("**/api/**", (r) => r.abort());
  const seen: [string, (p: Page) => Locator][] = [
    ["/rollout", (p) => p.getByTestId("payback").filter({ hasText: /\d/ })],
    ["/ledger", (p) => p.getByRole("article", { name: /Receipt R\d+/ }).first()],
    ["/cluster", (p) => p.getByText("Chakhaji solar pump 3", { exact: true }).first()],
    ["/drive", (p) => p.getByRole("button", { name: "Switch to flour mill" })],
    ["/passport/P2", (p) => p.getByRole("img", { name: /Scorecard \d+ of 100/ })],
    ["/trace", (p) => p.getByRole("button", { name: /कतेक लागत/ })],
    ["/lab", (p) => p.getByTestId("compare")],
    ["/twin", (p) => p.getByText(/Water is going to/)],
    ["/mitra", (p) => p.getByText("07:00–11:30").first()],
    ["/phone", (p) => p.getByText("The farmer phone needs the server")],
  ];
  for (const [path, what] of seen) {
    await page.goto(path);
    await expect(what(page), path).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText(path === "/mitra" ? "सर्वर जवाब नहीं दे रहा" : "This is a saved copy"), path).toBeVisible();
  }
});

test("a server that hangs: the saved copy after a few seconds, the real answer when it comes", async ({ page }) => {
  let held: (() => void)[] = [];
  await page.route("**/api/**", async (r) => {
    await new Promise<void>((go) => held.push(go));
    await r.continue().catch(() => {});
  });
  await page.goto("/rollout");
  await expect(page.getByText("This is a saved copy")).toBeVisible({ timeout: 8_000 });
  await expect(page.getByTestId("payback").filter({ hasText: /\d/ })).toBeVisible();
  await page.unroute("**/api/**");
  held.forEach((go) => go());
  held = [];
  await expect(page.getByText("This is a saved copy")).toHaveCount(0, { timeout: 8_000 });
  await expect(page.getByTestId("payback").filter({ hasText: /\d/ })).toBeVisible();
});

test("the operator app keeps its last answers on the phone and says they are old, and no other page does", async ({ page, context }) => {
  await page.goto("/mitra");
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload(); // from here on the worker answers for the page
  await expect.poll(() => page.evaluate(async () => (await (await caches.open("sinchai-data-v3")).keys()).filter((k) => k.url.includes("/api/bookings")).length)).toBe(1);
  await expect(page.getByText("पिछला डेटा दिखा रहे हैं")).toHaveCount(0);
  await context.setOffline(true);
  await expect(page.getByText("इंटरनेट नहीं है: पिछला डेटा दिखा रहे हैं")).toBeVisible();
  await context.setOffline(false);
  await context.route("**/api/**", (r) => r.abort()); // the network is there, the server is not
  await expect(page.getByText("सर्वर जवाब नहीं दे रहा: पिछला डेटा दिखा रहे हैं")).toBeVisible({ timeout: 10_000 });
  const old = await page.evaluate(async () => (await fetch("/api/bookings", { headers: { "X-Village": document.cookie.match(/village=(\w+)/)![1] } })).headers.get("X-Saved"));
  expect(old).toBe("1");
  await context.unroute("**/api/**");
  await expect(page.getByText("पिछला डेटा दिखा रहे हैं")).toHaveCount(0, { timeout: 10_000 });
  expect(await page.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).map((r) => new URL(r.scope).pathname))).toEqual(["/mitra"]);
  await page.goto("/twin");
  expect(await page.evaluate(() => navigator.serviceWorker.controller)).toBeNull();
});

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
  test("the cloud is shown as its end picture at once", async ({ page, request }) => {
    await request.post("/api/demo/reset");
    await page.goto("/twin");
    await page.getByRole("banner").getByRole("button", { name: "Go to the cloud" }).click();
    await expect(page.getByTestId("cloud").locator("[data-done=true]")).toBeVisible({ timeout: 40_000 });
    await expect(page.getByTestId("cloud").locator("svg text").filter({ hasText: /\d+:\d\d [ap]m/ })).toBeInViewport({ timeout: 2_000 });
    await request.post("/api/demo/reset");
  });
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

test("a farmer who hears no is one press away, and can have the other pump asked", async ({ page }) => {
  await page.goto("/phone");
  await page.getByRole("button", { name: /Ring as .+, who hears no/ }).click();
  await expect(page.getByText(/the solar pump cannot fill your \d+ kattha .+ I will call if a place becomes free/).first()).toBeVisible();
  await page.getByRole("group", { name: "Keypad" }).getByRole("button", { name: "1", exact: true }).click();
  await expect(page.getByText(/I will ask .+ and ring you back: \d+ hours, about ₹[\d,]+, paid to/).first()).toBeVisible();
  await expect(page.getByText(/validation|less than or equal|did not work/i)).toHaveCount(0);
});

test("the operator asks the owner of the other pump, and the farmer gets the answer by phone @mobile", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  const askFor = async (farmer_id: string) => {
    const call = await (await request.post("/api/channels/ivr/missed_call", { data: { farmer_id } })).json();
    await request.post("/api/channels/ivr/say", { data: { session_id: call.session_id, dtmf: "1" } });
  };
  await askFor("P2H08");
  await askFor("H31");
  await page.goto("/mitra");
  const asks = page.getByTestId("asks");
  await expect(asks.getByRole("button", { name: "नहीं आ सकते" })).toHaveCount(2);
  await expect(asks).toContainText("ममता कुमारी के खेत के लिए: 6 घंटे, लगभग ₹720");
  await expect(page.getByTestId("told-no")).toContainText("दूसरे पंप वाले से पूछ रहे हैं");
  await page.getByRole("button", { name: "English" }).click();
  const mamta = asks.locator("div").filter({ hasText: "For the field of Mamta Kumari" }).first();
  await mamta.getByRole("button", { name: "Can come", exact: true }).click();
  await expect(asks).toContainText(/Mamta Kumari was called: .+ is coming\./);
  await asks.getByRole("button", { name: "Cannot come" }).click();
  await expect(asks).toContainText(/Shanti Devi was called: .+ cannot come\. Saathi named the next pump, that of .+\./);
  const calls = (await (await request.get("/api/channels/callbacks")).json()) as { name: string }[];
  expect(calls.map((c) => c.name).sort()).toEqual(["Mamta Kumari", "Shanti Devi"]);
  await request.post("/api/demo/reset");
});

test("the keys that count light up, also in the list of pumps, and the keyboard goes on to the next one", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await page.goto("/phone");
  const lit = page.getByRole("group", { name: "Keypad" }).locator(".lit");
  await page.getByRole("button", { name: /^Ring as .+, who hears no$/ }).click();
  await expect(lit).toHaveText(["1", "2"]);
  await page.getByRole("button", { name: /tell me the other pumps/ }).click();
  await expect(lit).toHaveText(["1", "2", "0"]);
  await lit.first().click();
  await expect(page.getByTestId("talk")).toContainText("The operator now asks the owner of that pump");
  await expect(page.getByText("Asked the operator to ask the other pump's owner")).toBeVisible();
  // Only the keyboard: Enter on Missed call, on 1 and on Pay.
  await request.post("/api/demo/reset");
  await page.reload();
  await page.getByRole("button", { name: "Missed call" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "1", exact: true })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: /^Pay ₹/ })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Unlock code")).toBeFocused();
  await request.post("/api/demo/reset");
});

test("a second phone joins, books and pays, and rings with its new time when the cloud comes", async ({ page, request, browser }) => {
  await request.post("/api/demo/reset");
  await page.goto("/twin#your-phone");
  const own = page.getByTestId("your-phone");
  await expect(own.getByRole("img", { name: /^QR code/ })).toBeVisible();
  await expect(own.getByRole("button", { name: "Go to the cloud" })).toBeDisabled();
  // Two phones of their own: no cookie and no header of this test, only the link behind the code.
  const phones = [];
  for (const lang of ["हिन्दी", "English"]) {
    const other = await browser.newContext({ storageState: { cookies: [], origins: [] }, extraHTTPHeaders: {}, viewport: { width: 390, height: 844 } });
    const phone = await other.newPage();
    await phone.goto(`${new URL(page.url()).origin}/join?village=${process.env.E2E_VILLAGE ?? "e2evillage"}`);
    await phone.getByRole("button", { name: lang }).click();
    await expect(phone.getByTestId("field")).toContainText(lang === "English" ? /\d+ kattha of (wheat|maize|potatoes|vegetables)/ : /\d+ कट्ठा (गेहूँ|मक्का|आलू|सब्ज़ी)/);
    await expect(phone.locator("body")).not.toContainText(/m²|_/);
    await phone.getByRole("button", { name: lang === "English" ? "Missed call" : "मिस्ड कॉल" }).click();
    await phone.getByRole("button", { name: /^1 · (Yes|हाँ)$/ }).click();
    await phone.getByRole("button", { name: /₹\d+/ }).click();
    await expect(phone.getByText(/\d{3} \d{3} \d{3}/)).toBeVisible();
    const joined = (await (await request.get("/api/events/recent?kind=joined&limit=1")).json()) as { farmer_id: string; name: string }[];
    phones.push({ other, phone, ...joined[0] });
    await expect(phone.getByRole("heading", { level: 1 })).toHaveText(lang === "English" ? joined[0].name : /^[ऀ-ॿ ]+$/);
  }
  await expect(own.getByText(/has paid for/)).toHaveCount(2);
  await own.getByRole("button", { name: "Go to the cloud" }).click();
  const spoken = (t: string) => `${((Number(t.slice(0, 2)) + 11) % 12) + 1}:${t.slice(3, 5)}`;
  for (const { phone, name, farmer_id } of phones) {
    const ring = phone.getByTestId("ring");
    await expect(ring).toBeVisible({ timeout: 40_000 });
    const his = ((await (await request.get("/api/bookings")).json()) as { farmer_id: string; status: string; slot_start: string; slot_end: string }[]).find((b) => b.farmer_id === farmer_id && b.status !== "cancelled")!;
    if (his.slot_end) await expect(ring).toContainText(new RegExp(`${spoken(his.slot_start)}|${spoken(his.slot_end)}`));
    await expect(own).toContainText(`${name.split(" ")[0]}'s phone: “`);
  }
  // The night does not take the farmer away from the phone.
  const { phone: mine, name: me } = phones[1];
  await request.post("/api/demo/next-morning");
  await expect(mine.getByText(/25 February 2024/)).toBeVisible({ timeout: 10_000 });
  await expect(mine.getByRole("heading", { level: 1 })).toHaveText(me);
  await expect(mine.getByText(/The day has started again/)).toHaveCount(0);
  await mine.screenshot({ path: "test-results/next-morning-phone.png", fullPage: true });
  for (const { other } of phones) await other.close();
  await request.post("/api/demo/reset");
});

test("the clock of the home page never goes back, and its first figures are in the page itself", async ({ page, request }) => {
  const html = await (await request.get("/")).text();
  expect(html).toMatch(/In a whole year it ran (<!-- -->)?72(<!-- -->)? hours/);
  expect(html).toMatch(/487(<!-- -->)? to (<!-- -->)?866/);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.waitForTimeout(1500);
  const minutes = async () => {
    const [, h, m, half] = (await page.locator("[data-hud=clock]").innerText()).match(/(\d+):(\d\d) ([ap]m)/)!;
    return ((Number(h) % 12) + (half === "pm" ? 12 : 0)) * 60 + Number(m);
  };
  const seen: number[] = [];
  for (let i = 0; i < 90; i++) {
    await page.mouse.wheel(0, 260);
    await page.waitForTimeout(110);
    seen.push(await minutes());
  }
  expect(seen.at(-1)).toBeGreaterThan(1070);
  expect(seen.filter((m, i) => i > 0 && m < seen[i - 1] - 1)).toEqual([]);
});

test("while the day is played the page says so and never shows the morning's sentence", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await page.goto("/twin");
  await expect(page.getByText("It is 6 am and the sun is not up yet")).toBeVisible();
  // A slow line: the answer to the long day comes three seconds late.
  await page.route("**/api/demo/run_to", async (r) => { await new Promise((go) => setTimeout(go, 3000)); await r.continue(); });
  await page.evaluate(() => {
    const w = window as unknown as { lines: string[] };
    w.lines = [];
    setInterval(() => w.lines.push(document.querySelector("main")!.innerText), 40);
  });
  await page.getByRole("banner").getByRole("button", { name: "Go to the cloud" }).click();
  await expect(page.getByRole("banner").getByRole("button", { name: "Playing the day…" })).toBeDisabled({ timeout: 500 });
  await page.evaluate(() => { (window as unknown as { lines: string[] }).lines.length = 0; });
  await expect(page.getByTestId("cloud-line")).toContainText("now until", { timeout: 40_000 });
  await page.waitForTimeout(4000);
  const lines = await page.evaluate(() => (window as unknown as { lines: string[] }).lines);
  expect(lines.length).toBeGreaterThan(40);
  expect(lines.filter((l) => /sun is not up yet|nobody was called/.test(l))).toEqual([]);
  await request.post("/api/demo/reset");
});

test("the notice that the server is away stands under the header, covers nothing and can be closed @mobile", async ({ page }) => {
  await page.route("**/api/**", (r) => r.abort());
  for (const path of ["/twin", "/"]) {
    await page.goto(path);
    const note = page.getByTestId("away");
    await expect(note).toBeVisible({ timeout: 10_000 });
    const box = (await note.boundingBox())!;
    const next = (await page.locator(path === "/" ? "h1" : "main").boundingBox())!;
    expect(next.y).toBeGreaterThanOrEqual(box.y + box.height - 1);
    await note.getByRole("button", { name: "Close" }).click();
    await expect(note).toHaveCount(0);
  }
});

test("the farmer phone forgets that the server was away as soon as it answers again", async ({ page }) => {
  await page.goto("/phone");
  await expect(page.getByRole("combobox", { name: "Farmer" })).toHaveValue("H01");
  await page.route("**/api/channels/ivr/**", (r) => r.abort());
  await page.getByRole("button", { name: "Missed call" }).click();
  await expect(page.getByText("The farmer phone needs the server")).toBeVisible();
  await page.unroute("**/api/channels/ivr/**");
  await expect(page.getByText("The farmer phone needs the server")).toHaveCount(0, { timeout: 8_000 });
});

test("buttons and commands stand among the steps as sentences, and the receipts say how many there are", async ({ page, request }) => {
  await request.post("/api/agents/planner", { data: { text: "what if cloud 13-15 50%", session_id: "e2e" } });
  await page.goto("/mitra"); // opens the cash book
  await page.waitForTimeout(800);
  await page.goto("/trace");
  await expect(page.getByRole("button", { name: /How much money came in today\?/ }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: /What if a cloud takes 50% of the sun from 1 pm to 3 pm\?/ }).first()).toBeVisible();
  for (const line of await page.getByRole("main").getByRole("listitem").getByRole("button").allInnerTexts()) expect(line).not.toMatch(/[a-z]_[a-z]|\{|<callback>/);
  await page.goto("/ledger");
  await expect(page.getByTestId("up-to")).toHaveText(/^\d+ of 60, scroll for more$/);
  await page.getByRole("region", { name: "All receipts table" }).evaluate((e) => e.scrollTo(0, e.scrollHeight));
  await expect(page.getByTestId("up-to")).toHaveText("60 of 60");
  // Both pages of the accounts begin on the same day, and one pump's passport has its place in the menu.
  await expect(page.getByText(/1 Mar 2023 to/).first()).toBeVisible();
  await page.goto("/hisaab");
  await expect(page.getByText(/1 Mar 2023 to/).first()).toBeVisible();
  await page.goto("/passport/P2");
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Three pumps" })).toHaveAttribute("aria-current", "page");
});

test("the operator sees kattha and where the field lies", async ({ page }) => {
  await page.goto("/mitra");
  await expect(page.getByText(/\d+ (कट्ठा|kattha) /).first()).toBeVisible();
  await expect(page.getByText(/पंप से \d+ मीटर|\d+ m (north|south|east|west)/).first()).toBeVisible();
});

test("the operator sees who was told no today and until when they need water @mobile", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await page.goto("/mitra");
  const list = page.getByTestId("told-no");
  await expect(list.getByRole("heading", { name: "आज जिन्हें मना किया" })).toBeVisible();
  await expect(list.getByText("जगह का इंतज़ार").first()).toBeVisible();
  await page.getByRole("button", { name: "English" }).click();
  await expect(list.getByText(/^needs water by \w+day/).first()).toBeVisible();
});

test("after the cloud the day goes on to the evening and the next morning, and Reset leads back to the first day @mobile", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await request.post("/api/demo/run_to", { data: { hhmm: "17:10" } });
  await page.goto("/twin");
  const menu = page.getByRole("button", { name: "Menu", exact: true });
  const press = async (name: string) => {
    if (await menu.isVisible()) await menu.click();
    await page.getByRole("button", { name, exact: true }).filter({ visible: true }).click();
  };
  await press("To the evening");
  await expect(page.getByText(/^The sun is down/)).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "Go on to the next morning" }).click();
  await expect(page.getByText(/It is 6 am on day 2 of 7/)).toBeVisible({ timeout: 20_000 });
  const state = await (await request.get("/api/state")).json();
  expect([state.day, state.clock]).toEqual(["2024-02-25", "06:00"]);
  await page.getByText("What happened today").click();
  await expect(page.getByText(/The morning of 25 February 2024/)).toBeVisible();
  await expect(page.getByText(/^A cloud came at/)).toHaveCount(0);
  if (await menu.isVisible()) await menu.click();
  await expect(page.getByRole("button", { name: "To the evening" }).filter({ visible: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Go to the cloud" }).filter({ visible: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Reset", exact: true }).filter({ visible: true }).click();
  await expect(page.getByText(/It is 6 am and the sun is not up yet/)).toBeVisible({ timeout: 20_000 });
});

test("a later day does not go back in time, and every page follows it", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  await request.post("/api/demo/next-morning");
  await request.post("/api/demo/run_to", { data: { hhmm: "11:00" } });
  await page.goto("/twin");
  await expect(page.getByText("25 February 2024 · day 2 of 7")).toBeVisible();
  const strip = page.getByRole("slider", { name: "Simulated time of day" }).filter({ visible: true });
  await strip.focus();
  await page.keyboard.press("Home");
  await expect(page.getByText("This day only goes forward. Reset goes back to the first day.")).toBeVisible();
  expect((await (await request.get("/api/state")).json()).clock >= "11:00").toBe(true);
  for (const path of ["/planner", "/phone", "/cluster", "/ledger", "/mitra"]) {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    expect(errors, path).toEqual([]);
    await expect(page.getByText(/At 11:30 a cloud comes/)).toHaveCount(0);
  }
  await request.post("/api/demo/reset");
});

test("a visitor whose day was lost with a restart of the server is told so once", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  let since = "2026-01-01T00:00:00+00:00", clock = "12:00";
  await page.route("**/api/state", async (route) => {
    const r = await route.fetch();
    await route.fulfill({ response: r, json: { ...(await r.json()), server_since: since, clock } });
  });
  await page.goto("/ledger");
  await expect(page.getByText("12:00").filter({ visible: true }).first()).toBeVisible();
  const notice = page.getByText(/The demo server was started again/);
  await expect(notice).toHaveCount(0);
  [since, clock] = ["2026-01-02T00:00:00+00:00", "06:00"];
  await expect(notice).toBeVisible({ timeout: 10_000 });
  await notice.locator("..").getByRole("button", { name: "Close" }).click();
  await page.waitForTimeout(2500);
  await expect(notice).toHaveCount(0);
});
