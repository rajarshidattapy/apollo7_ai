import { defineConfig, devices } from "@playwright/test";
import { randomUUID } from "node:crypto";

const apiUrl = process.env.E2E_API_URL ?? "http://127.0.0.1:8100";
const userId = process.env.E2E_USER_ID ?? randomUUID();
const browserExecutable =
  process.env.E2E_BROWSER_EXECUTABLE ??
  "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [
    {
      name: "desktop-chrome",
      use: {
        ...devices["Desktop Chrome"],
        launchOptions: { executablePath: browserExecutable },
      },
    },
    {
      name: "mobile-chrome",
      use: {
        ...devices["Pixel 7"],
        launchOptions: { executablePath: browserExecutable },
      },
    },
    {
      name: "tablet-chrome",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 768, height: 1024 },
        launchOptions: { executablePath: browserExecutable },
      },
    },
  ],
  webServer: {
    command: [
      `NEXT_PUBLIC_API_URL=${apiUrl}`,
      `NEXT_PUBLIC_ORPHEUS_USER_ID=${userId}`,
      "npm run dev -- --hostname 0.0.0.0 --port 3000",
    ].join(" "),
    url: "http://localhost:3000/production",
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
