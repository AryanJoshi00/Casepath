import { existsSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

const windowsPython = "..\\.venv\\Scripts\\python.exe";
const python = existsSync(windowsPython) ? windowsPython.slice(3) : "python";

// The tests drive the built app, served by the real API on the invented log.
export default defineConfig({
  testDir: "e2e",
  workers: 2,
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: "list",
  outputDir: "test-results/output",
  use: { baseURL: "http://127.0.0.1:8224", trace: "retain-on-failure" },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], ...(process.platform === "win32" ? { channel: "msedge" } : {}) },
    },
  ],
  webServer: {
    command: `${python} -m casepath.cli build --sample && ${python} -m casepath.cli app --sample --port 8224`,
    cwd: "..",
    timeout: 120_000,
    url: "http://127.0.0.1:8224/api/results",
    reuseExistingServer: false,
  },
});
