import { expect, test } from "@playwright/test";

// The film in one go, on the rehearsal of Harsh's boards: call, link, ten seconds, evidence, and the farmer's second call. Needs a server started
// with `make bench-replay`; skipped on any other. There is one table for all villages, so run this file by itself.
test("one booking reference from the call to the farmer's question whether the water came", async ({ page, request }) => {
  const first = await (await request.get("/api/bench/usb")).json();
  test.skip(first.source !== "REPLAY" || !first.on, "no rehearsal on this server");
  await request.post("/api/demo/reset");
  const token = { Authorization: "Bearer dev-operator-token" };
  await request.post("/api/bench/usb/dry", { data: { dry: false }, headers: token });
  // Another test may have left a run open, and the page rightly wants that closed before the next one.
  await expect.poll(async () => (await (await request.get("/api/bench/usb")).json()).run?.phase, { timeout: 20_000 }).not.toBe("running");
  if ((await (await request.get("/api/bench/usb")).json()).run) await request.post("/api/bench/usb/close", { data: { water_seen: false, b_log: "", note: "" }, headers: token });
  const call = async (text: string) => {
    const { session_id } = await (await request.post("/api/channels/ivr/missed_call", { data: { farmer_id: "H01" } })).json();
    return (await (await request.post("/api/channels/ivr/say", { data: { session_id, text } })).json()).reply as string;
  };
  const booked = await call("हाँ, बुक कर दीजिए");
  const id = booked.match(/B\d+/)![0];

  await page.goto("/bench");
  await expect(page.getByTestId("source")).toContainText("REPLAY");
  const row = page.getByRole("listitem").filter({ hasText: id });
  await row.getByRole("button", { name: /Cash received/ }).click();
  await row.getByRole("button", { name: /Link the next run/ }).click();
  const now = page.getByTestId("usb");
  await expect(now).toHaveAttribute("data-phase", "linked");
  await expect(now).toContainText(id);
  await expect(now).toHaveAttribute("data-state", "PUMP_RUN", { timeout: 20_000 });
  await expect(now).toHaveAttribute("data-phase", "ended", { timeout: 20_000 });
  await expect(now).toHaveAttribute("data-state", "DONE");
  expect(await call("मेरी सिंचाई हुई या नहीं?")).toContain("जाँचना बाकी");

  await page.getByRole("button", { name: "Save the outcome" }).click();
  const outcome = page.getByTestId("outcome");
  await expect(outcome).toHaveAttribute("data-outcome", "review"); // nobody saw water yet, and board B's lines are missing
  await page.getByLabel("I saw the water arrive in the field").check();
  await page.getByRole("button", { name: "Take the lines of the rehearsal" }).click();
  await page.getByRole("button", { name: "Save the outcome" }).click();
  await expect(outcome).toHaveAttribute("data-outcome", "ran");
  await expect(outcome).toContainText("volume uncalibrated");
  const answer = await call("मेरी सिंचाई हुई या नहीं?");
  expect(answer).toContain("हाँ, सिंचाई हुई");
  expect(answer).toContain(id);

  // Low water: the pump refuses, and the farmer hears why.
  await page.getByLabel("Rehearse with low water").check();
  await row.getByRole("button", { name: /Link the next run/ }).click();
  await expect(now).toHaveAttribute("data-state", "DRY", { timeout: 20_000 });
  expect(await call("मेरी सिंचाई हुई या नहीं?")).toContain("पानी कम होने के कारण सिंचाई रुक गई");
  await page.getByLabel("Rehearse with low water").uncheck();
});
