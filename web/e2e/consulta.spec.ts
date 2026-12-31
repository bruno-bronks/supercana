import { expect, test, type Page } from "@playwright/test";
import { BASE } from "../playwright.config";

// Toda página: nenhum pedido fora da origem e nenhuma violação de CSP ou erro no console.
function watch(page: Page) {
  const problems: string[] = [];
  page.on("request", (req) => {
    if (new URL(req.url()).origin !== BASE) problems.push(`pedido externo: ${req.url()}`);
  });
  page.on("console", (msg) => {
    if (msg.type() === "error") problems.push(`console: ${msg.text()}`);
  });
  page.on("pageerror", (err) => problems.push(`erro: ${err.message}`));
  return problems;
}

test("página inicial com CSP estrita e API real", async ({ page }) => {
  const problems = watch(page);
  const resp = await page.goto("/");
  expect(resp?.status()).toBe(200);
  const csp = resp?.headers()["content-security-policy"] ?? "";
  expect(csp).toContain("script-src 'self'");
  expect(csp).not.toContain("unsafe");
  await expect(page.getByRole("status")).toHaveText("API ok, versão 1");
  expect(problems).toEqual([]);
});

test("busca → publicação", async ({ page }) => {
  const problems = watch(page);
  await page.goto("/#/busca");
  await page.getByRole("searchbox").fill("biomass");
  await page.getByRole("button", { name: "Buscar" }).click();
  await page.getByRole("link", { name: "Energy cane biomass yield in Brazil" }).click();
  await expect(page).toHaveURL(/#\/publicacao\/pub%3Adoi%3A10\.1%2Fa$/);
  await expect(page.getByRole("heading", { name: "Publicação" })).toBeVisible();
  await expect(page.getByText("H-001")).toBeVisible();
  expect(problems).toEqual([]);
});

test("cultivares → detalhe, com filtro e paginação", async ({ page }) => {
  const problems = watch(page);
  await page.goto("/#/cultivares");
  await expect(page.getByText("4 cultivares no filtro.")).toBeVisible();
  await page.getByLabel("Genótipo").selectOption("true");
  await expect(page.getByText("3 cultivares no filtro.")).toBeVisible();
  await page.getByRole("link", { name: "R570" }).click();
  await expect(page.getByRole("heading", { name: "Cultivar R570" })).toBeVisible();
  await expect(page.getByText("Nenhuma medida verificada para esta cultivar.")).toBeVisible();
  expect(problems).toEqual([]);
});

test("grafo SVG navegável por teclado", async ({ page }) => {
  const problems = watch(page);
  await page.goto("/#/grafo?e=trait:biomass");
  const svg = page.getByRole("img", { name: /^Grafo com \d+ nós e \d+ arestas$/ });
  await expect(svg).toBeVisible();
  const node = page.getByRole("button", { name: "Publicação: Energy cane biomass yield in Brazil" });
  await node.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("link", { name: "abrir publicação" }).click();
  await expect(page.getByRole("heading", { name: "Publicação" })).toBeVisible();
  expect(problems).toEqual([]);
});

test("gate mostra a decisão da API", async ({ page }) => {
  const problems = watch(page);
  await page.goto("/#/gate");
  await expect(page.getByText("não treinar", { exact: true })).toBeVisible();
  await expect(page.getByRole("table")).toContainText("trait:cellulose");
  // gate v5 (ADR-0030): a API entrega os campos de painel e a tela os mostra
  await expect(page.getByRole("columnheader", { name: "Marcadores comuns" })).toBeVisible();
  await expect(page.getByRole("table")).toContainText("nenhum painel ligado");
  expect(problems).toEqual([]);
});

test("hipótese com HTML no enunciado aparece como texto", async ({ page }) => {
  const problems = watch(page);
  await page.goto("/#/hipoteses");
  await expect(page.getByText("Teste <b>sintético</b> & enunciado")).toBeVisible();
  expect(await page.locator("main b").count()).toBe(0);
  expect(problems).toEqual([]);
});

test("sem token a API recusa e a tela explica", async ({ browser }) => {
  const ctx = await browser.newContext({ baseURL: BASE, extraHTTPHeaders: {} });
  const page = await ctx.newPage();
  await page.goto("/#/hipoteses");
  await expect(page.getByRole("alert")).toContainText("token portador ausente ou inválido");
  await expect(page.getByRole("alert")).toContainText("login pelo navegador");
  await ctx.close();
});

test("curadoria sem sessão oferece o login, sem dados", async ({ browser }) => {
  const ctx = await browser.newContext({ baseURL: BASE, extraHTTPHeaders: {} });
  const page = await ctx.newPage();
  await page.goto("/#/curadoria");
  await expect(page.getByRole("heading", { name: "Curadoria" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Entrar" })).toHaveAttribute("href", "/auth/login");
  await expect(page.getByRole("radio")).toHaveCount(0);
  await ctx.close();
});