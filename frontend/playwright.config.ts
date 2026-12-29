import { defineConfig } from "@playwright/test";

/**
 * Without E2E_BASE_URL this builds the app, serves it under the production CSP, and starts an API
 * on its own throwaway database. With it, the tests run against that site instead (CI points them
 * at the production containers), which must have the admin account below.
 */
process.env.E2E_ADMIN_EMAIL ??= "admin@e2e.test";
process.env.E2E_ADMIN_PASSWORD ??= "e2e-only-password";

const external = process.env.E2E_BASE_URL;
const python = process.platform === "win32" ? ".venv\\Scripts\\python" : "python";

export default defineConfig({
  testDir: "e2e",
  timeout: 180_000, // one test is a whole sale, from sign-up to review
  expect: { timeout: 15_000 },
  fullyParallel: true,
  workers: 3,
  retries: 0, // a flaky test is a bug, and sign-ups are limited to 10 an hour
  forbidOnly: Boolean(process.env.CI),
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: external ?? "http://localhost:4173",
    viewport: { width: 412, height: 915 },
    hasTouch: true,
    ignoreHTTPSErrors: Boolean(external), // Caddy signs its own certificate for localhost
    actionTimeout: 15_000,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
    // Installed Chrome locally, so no browser download is needed; Playwright's Chromium in CI.
    ...(process.env.CI ? {} : { channel: "chrome" }),
  },
  ...(external
    ? {}
    : {
        webServer: [
          {
            command: `${python} scripts/e2e_api.py`,
            cwd: "../backend",
            url: "http://localhost:8001/readyz",
            timeout: 90_000,
          },
          {
            command: "npm run build && npm run preview",
            env: { VITE_API_PROXY_TARGET: "http://localhost:8001" },
            url: "http://localhost:4173",
            timeout: 90_000,
          },
        ],
      }),
});
