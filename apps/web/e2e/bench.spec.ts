import { expect, test } from "@playwright/test";

// From the call to the receipt with the boards simulated. Needs a server started with `make bench-sim`; skipped on any other, and on one with real boards.
// There is one bench for all villages, so run this file by itself: another test may press Stop meanwhile.
test("a booking made on the call runs the pump for its minutes, stops by itself and gets a receipt", async ({ page, request }) => {
  test.setTimeout(240_000);
  const state = async () => (await request.get("/api/bench")).json();
  const first = await state();
  test.skip(!first.on || first.board !== "simulated", "no simulated bench on this server");
  await request.post("/api/demo/reset");
  if (first.stopped) {
    await page.goto("/bench");
    await page.getByRole("button", { name: /reset/ }).click();
  }

  await page.goto("/phone");
  await page.getByRole("button", { name: "Missed call" }).click();
  await page.getByRole("group", { name: "Keypad" }).getByRole("button", { name: "1", exact: true }).click();
  await expect(page.getByText("confirmed by farmer")).toBeVisible();

  await page.goto("/bench");
  const row = page.getByRole("listitem").filter({ hasText: "booked on the call" }).first();
  await expect(row).toBeVisible();
  await expect(row.getByRole("button", { name: /Send the booking/ })).toBeDisabled(); // not paid yet
  await row.getByRole("button", { name: /Cash received/ }).click();
  await expect(row.getByText(/code \d{9}/)).toBeVisible();
  await page.getByLabel("Runs for").selectOption("1");
  await row.getByRole("button", { name: /Send the booking/ }).click();

  const now = page.getByTestId("bench");
  await expect(now).toHaveAttribute("data-phase", "waiting", { timeout: 10_000 });
  await expect(now).toHaveAttribute("data-phase", "running", { timeout: 130_000 });
  await expect(now.getByText("The pump is running")).toBeVisible();
  await expect(now).toHaveAttribute("data-phase", "over", { timeout: 80_000 });
  await expect(now.getByText("Done. The pump stopped by itself")).toBeVisible();
  const { run } = await state();
  expect(run.ran_s).toBeGreaterThanOrEqual(56);
  expect(run.ran_s).toBeLessThanOrEqual(64);
  await expect(page.getByRole("heading", { name: "Receipt" })).toBeVisible();
});

test("the stop button holds the pump until somebody resets it", async ({ page, request }) => {
  const first = await (await request.get("/api/bench")).json();
  test.skip(!first.on || first.board !== "simulated", "no simulated bench on this server");
  await page.goto("/bench");
  await page.getByRole("button", { name: "Stop the pump now" }).click();
  const now = page.getByTestId("bench");
  await expect(now).toHaveAttribute("data-phase", "stopped");
  await page.getByRole("button", { name: /reset/ }).click();
  await expect(now).not.toHaveAttribute("data-phase", "stopped");
});
