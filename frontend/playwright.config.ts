import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5151",
    ...devices["Desktop Firefox"],
  },
  webServer: {
    command: "python -m tests.browser_server",
    cwd: "..",
    url: "http://127.0.0.1:5151/api/v1/health",
    reuseExistingServer: false,
    timeout: 30000,
  },
});
