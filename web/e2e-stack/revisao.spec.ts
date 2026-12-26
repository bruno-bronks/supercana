import { expect, test, type Page } from "@playwright/test";

// Fluxo completo com Keycloak real (INV-62, INV-63, INV-64; T42, T43): login com senha, revisão
// bloqueada sem passkey, step-up com passkey (autenticador WebAuthn virtual do Chromium, com
// verificação do usuário), gravação do lote e um lote por passkey.
// só o processo do Playwright (Node) lê o ambiente; sem @types/node no projeto
const env = (globalThis as unknown as { process: { env: Record<string, string | undefined> } }).process.env;
const USER = env.E2E_USER ?? "";
const PASSWORD = env.E2E_PASSWORD ?? "";

async function passwordLogin(page: Page) {
  await page.locator("#password").waitFor();
  // na reautenticação do step-up o usuário vem fixo; só a senha é pedida
  if (await page.locator("input#username").isVisible()) await page.locator("#username").fill(USER);
  await page.locator("#password").fill(PASSWORD);
  await page.locator("#kc-login").click();
}

test("login, step-up com passkey e gravação de um lote", async ({ page, context }) => {
  test.skip(!USER || !PASSWORD, "rode por scripts/stack_e2e.py (cria o usuário de teste)");
  const cdp = await context.newCDPSession(page);
  await cdp.send("WebAuthn.enable");
  await cdp.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  });
  page.on("dialog", (d) => void d.accept("chave-e2e"));

  await page.goto("/#/curadoria");
  await page.getByRole("link", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/:8444\/realms\/biogen\//);
  await passwordLogin(page);
  // primeiro login: cadastro obrigatório da passkey (ação exigida pelo administrador)
  await expect(async () => {
    if (page.url().includes(":8444/")) {
      await page.waitForLoadState("load");
      await page.locator("#registerWebAuthn").click({ timeout: 5_000 });
    }
    await expect(page).toHaveURL(/:8443\/#\/$/, { timeout: 10_000 });
  }).toPass({ timeout: 90_000 });

  const session = await page.request.get("/v1/session");
  expect(session.status()).toBe(200);
  const s = (await session.json()) as { sub: string; review_allowed: boolean };
  expect(s.review_allowed).toBe(false);

  await page.goto("/#/curadoria");
  const lote = page.getByRole("article", { name: "Lote lote-sintetico.jsonl" });
  await expect(lote).toBeVisible();
  await lote.getByLabel("confirmar").check();
  await lote.getByRole("button", { name: /Confirmar com a passkey/ }).click();

  // step-up: o Keycloak pede a senha de novo (prompt=login) e depois a passkey
  await expect(page).toHaveURL(/:8444\/realms\/biogen\//);
  await passwordLogin(page);
  // o botão só funciona depois que o script da página carrega; com a máquina carregada, repete
  await expect(async () => {
    if (page.url().includes(":8444/")) {
      await page.waitForLoadState("load");
      await page.locator("#authenticateWebAuthnButton").click({ timeout: 5_000 });
    }
    await expect(page).toHaveURL(/:8443\/#\/curadoria$/, { timeout: 10_000 });
  }).toPass({ timeout: 90_000 });
  const back = page.getByRole("article", { name: "Lote lote-sintetico.jsonl" });
  await expect(back.getByLabel("confirmar")).toBeChecked(); // decisões restauradas (mesmo SHA)
  await back.getByRole("button", { name: /Gravar lote/ }).click();
  await expect(back.getByRole("status")).toContainText("inseridas: 1");

  const after = (await (await page.request.get("/v1/session")).json()) as { sub: string; review_allowed: boolean };
  expect(after.sub).toBe(s.sub);
  expect(after.review_allowed).toBe(false); // um lote por passkey
});