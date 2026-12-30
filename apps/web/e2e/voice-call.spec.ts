import { expect, test } from "@playwright/test";

// A microphone made of beeps, and nobody to ask for it.
test.use({ permissions: ["microphone"], launchOptions: { args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] } });

test("the phone rings back, the farmer speaks, and the yes books @mobile", async ({ page, request }) => {
  await request.post("/api/demo/reset");
  // The voice service is played by the test; the call, the answer and the booking are the server's own.
  await page.route("**/api/voice", (r) => r.fulfill({ json: { on: true, engine: "Sarvam AI", trouble: null } }));
  const wav = Buffer.concat([Buffer.from("52494646243e000057415645666d74201000000001000100803e0000007d0000020010006461746100", "hex"), Buffer.from([0x3e, 0, 0]), Buffer.alloc(15872)]);
  await page.route("**/voice/*", (r) => r.fulfill({ contentType: "audio/wav", body: wav }));
  const sent: { mime: string; audio_b64: string }[] = [];
  await page.route("**/api/channels/ivr/hear", async (r) => {
    const q = r.request().postDataJSON();
    sent.push(q);
    const text = sent.length === 1 ? "कतेक लागत?" : "हँ, बुक करू।"; // a question first: it is answered and books nothing
    const said = await request.post("/api/channels/ivr/say", { data: { session_id: q.session_id, text } });
    await r.fulfill({ json: { ...(await said.json()), heard: text } });
  });
  await page.goto("/phone");
  await page.getByRole("button", { name: "Call the pump with your voice" }).click();
  const call = page.getByTestId("call");
  await expect(call).toHaveAttribute("data-phase", "ringing", { timeout: 15_000 });
  await call.getByRole("button", { name: "उठाउ" }).click();
  for (const n of [1, 2]) {
    await call.getByRole("button", { name: /^आब बाजू/ }).click({ timeout: 15_000 }); // the farmer has finished
    await expect.poll(() => sent.length).toBe(n);
    if (n === 1) expect((await (await request.get("/api/farmers/H01")).json()).bookings).toEqual([]);
  }
  await expect(call).toHaveCount(0, { timeout: 15_000 });
  expect(sent[0].mime).toMatch(/^audio\//);
  expect(sent[0].audio_b64.length).toBeGreaterThan(500);
  await expect(page.getByText("confirmed by farmer")).toBeVisible();
  expect((await (await request.get("/api/farmers/H01")).json()).bookings.length).toBe(1);
  await request.post("/api/demo/reset");
});
