import { defineConfig, devices } from "@playwright/test";

// Ponta a ponta contra o servidor Python real com instantâneo sintético (scripts/serve_fixture.py).
// O token é o sintético dos testes (tests/snapshot_fixture.py); o login real chega na etapa 4.
export const PORT = 8799;
export const BASE = `http://127.0.0.1:${PORT}`;
export const FIXTURE_TOKEN = "t".repeat(40);

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30_000,
  reporter: [["list"]],
  use: {
    baseURL: BASE,
    extraHTTPHeaders: { Authorization: `Bearer ${FIXTURE_TOKEN}` },
    trace: "off",
    screenshot: "off",
    video: "off",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `uv run --frozen --no-sync python ../scripts/serve_fixture.py --port ${PORT}`,
    url: `${BASE}/v1/health`,
    reuseExistingServer: false,
    timeout: 60_000,
    stdout: "ignore",
    stderr: "pipe",
  },
});
