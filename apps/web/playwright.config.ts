import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.BASE_URL ?? "http://localhost:3000";
const village = process.env.E2E_VILLAGE ?? "e2evillage"; // another one for each part when the suite runs in parts

// Expects the API on :8000 and the web app on BASE_URL (default http://localhost:3000).
export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL, trace: "off",
    // Pages (cookie) and direct API calls (header) share one private village, so a run never touches anybody else's day.
    extraHTTPHeaders: { "X-Village": village },
    storageState: { cookies: [{ name: "village", value: village, domain: new URL(baseURL).hostname, path: "/", expires: -1, httpOnly: false, secure: false, sameSite: "Lax" }], origins: [] },
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] }, grep: /@mobile/ },
  ],
});
