import { defineConfig, devices } from "@playwright/test";

// Ponta a ponta com a pilha local (Sprint 11, etapa 5): Caddy com TLS interno, Keycloak real e o
// servidor Python com dados sintéticos (scripts/serve_stack_fixture.py). Quem sobe a pilha, cria
// o usuário de teste e passa as variáveis é scripts/stack_e2e.py.
// só o processo do Playwright (Node) lê o ambiente; sem @types/node no projeto
const env = (globalThis as unknown as { process: { env: Record<string, string | undefined> } }).process.env;
const SITE = env.STACK_SITE ?? "localhost";
export const STACK_BASE = `https://${SITE}:8443`;

export default defineConfig({
  testDir: "e2e-stack",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 180_000,
  expect: { timeout: 30_000 },
  reporter: [["list"]],
  use: {
    baseURL: STACK_BASE,
    // a raiz da CA interna do Caddy não está no repositório de confiança do Chromium de teste
    ignoreHTTPSErrors: true,
    trace: "off",
    screenshot: "only-on-failure",
    video: "off",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "uv run --frozen --no-sync python ../scripts/serve_stack_fixture.py --port 8765",
    url: "http://127.0.0.1:8765/v1/health",
    reuseExistingServer: false,
    timeout: 120_000,
    stdout: "pipe",
    stderr: "pipe",
  },
});