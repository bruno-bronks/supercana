import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Curadoria, STORAGE_PREFIX } from "./curadoria";

type Reply = { status?: number; body?: unknown };
type Call = { url: string; init: RequestInit | undefined };

const SHA = "a".repeat(64);
const HOSTILE = '<img src=x onerror="alert(1)">';
const CARD = {
  drafted_by: "humano",
  publication: "pub:doi:10.1/a",
  title: `Energy cane ${HOSTILE}`,
  locator: "Table 2",
  cultivar: "VMC 95-212",
  trait: "trait:biomass",
  value: 30.1,
  unit: "t/ha",
  basis: "dry",
  method: "colheita",
  context: { site: "Florida" },
  excerpt: "VMC 95-212 yielded 30.1",
  unit_excerpt: "t/ha",
  context_excerpts: {},
  header_excerpt: null,
  method_class: "plot-harvest",
  tissue: "aboveground",
};
const DRAFTS = {
  drafts: [
    { name: "lote.jsonl", status: "valid", draft_sha256: SHA, rows: 3, already_recorded: 1, pending: [CARD, { ...CARD, value: 31 }] },
    { name: "ruim.jsonl", status: "invalid", problems: 2 },
    { name: "grande.jsonl", status: "unreadable" },
  ],
};
const SESSION = { sub: "u-1", csrf: "c".repeat(43), review_allowed: true, review_until: 2_000_000_000 };
const SUMMARY = { draft_sha256: SHA, rows: 3, already_recorded: 1, confirmed: 1, rejected: 1, skipped: 0, not_reviewed: 0, inserted: 1 };

let calls: Call[] = [];
let assigned: string[] = [];

function stub(table: Record<string, Reply>) {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      const key = `${init?.method ?? "GET"} ${url}`;
      const r = table[key] ?? { status: 404, body: { detail: "rota inexistente" } };
      return new Response(r.body === undefined ? null : JSON.stringify(r.body), { status: r.status ?? 200 });
    }),
  );
}

function open() {
  return render(<Curadoria navigate={(u) => assigned.push(u)} />);
}

beforeEach(() => {
  assigned = [];
  sessionStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Curadoria", () => {
  it("sem sessão, oferece o login em vez de inventar dados", async () => {
    stub({ "GET /v1/session": { status: 401, body: { detail: "sessão ausente ou expirada" } } });
    open();
    const link = await screen.findByRole("link", { name: "Entrar" });
    expect(link.getAttribute("href")).toBe("/auth/login");
    expect(calls.map((c) => c.url)).toEqual(["/v1/session"]);
  });

  it("lista lotes; inválido e ilegível aparecem sem linhas para confirmar (INV-64)", async () => {
    stub({ "GET /v1/session": { body: SESSION }, "GET /v1/curation/drafts": { body: DRAFTS } });
    const { container } = open();
    expect(await screen.findByText(/lote\.jsonl/)).toBeTruthy();
    expect(screen.getByText(/ruim\.jsonl: inválido, 2 problemas/)).toBeTruthy();
    expect(screen.getByText(/grande\.jsonl: ilegível/)).toBeTruthy();
    expect(screen.getAllByRole("radiogroup")).toHaveLength(2);
    // texto da API é texto (INV-66)
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getAllByText(/Energy cane <img/).length).toBeGreaterThan(0);
  });

  it("mostra a classe do método e o tecido de cada medida (esquema v2)", async () => {
    stub({ "GET /v1/session": { body: SESSION }, "GET /v1/curation/drafts": { body: DRAFTS } });
    open();
    expect(await screen.findAllByText("Classe do método: plot-harvest · tecido: aboveground")).toHaveLength(2);
  });

  it("nenhuma decisão vem marcada; enviar exige todas", async () => {
    stub({ "GET /v1/session": { body: SESSION }, "GET /v1/curation/drafts": { body: DRAFTS } });
    open();
    await screen.findByText(/lote\.jsonl/);
    const radios = screen.getAllByRole("radio") as HTMLInputElement[];
    expect(radios).toHaveLength(6);
    expect(radios.every((r) => !r.checked)).toBe(true);
    const send = screen.getByRole("button", { name: /Gravar lote/ }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    const groups = screen.getAllByRole("radiogroup");
    fireEvent.click(within(groups[0]!).getByLabelText("confirmar"));
    expect(send.disabled).toBe(true);
  });

  it("grava com CSRF e mostra o resumo real devolvido pela API", async () => {
    stub({
      "GET /v1/session": { body: SESSION },
      "GET /v1/curation/drafts": { body: DRAFTS },
      "POST /v1/curation/review": { body: SUMMARY },
    });
    open();
    await screen.findByText(/lote\.jsonl/);
    const groups = screen.getAllByRole("radiogroup");
    fireEvent.click(within(groups[0]!).getByLabelText("confirmar"));
    fireEvent.click(within(groups[1]!).getByLabelText("rejeitar"));
    fireEvent.click(screen.getByRole("button", { name: /Gravar lote/ }));
    expect(await screen.findByText(/inseridas: 1/)).toBeTruthy();
    const post = calls.find((c) => c.init?.method === "POST");
    expect(post?.url).toBe("/v1/curation/review");
    const headers = new Headers(post?.init?.headers);
    expect(headers.get("X-CSRF-Token")).toBe(SESSION.csrf);
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(post?.init?.credentials).toBe("same-origin");
    expect(JSON.parse(String(post?.init?.body))).toEqual({
      draft: "lote.jsonl",
      draft_sha256: SHA,
      decisions: ["confirmed", "rejected"],
    });
  });

  it("sem step-up recente, guarda as decisões e vai confirmar a passkey", async () => {
    stub({
      "GET /v1/session": { body: { ...SESSION, review_allowed: false, review_until: null } },
      "GET /v1/curation/drafts": { body: DRAFTS },
    });
    open();
    await screen.findByText(/lote\.jsonl/);
    const groups = screen.getAllByRole("radiogroup");
    fireEvent.click(within(groups[0]!).getByLabelText("pular"));
    fireEvent.click(within(groups[1]!).getByLabelText("confirmar"));
    fireEvent.click(screen.getByRole("button", { name: /Confirmar com a passkey/ }));
    expect(assigned).toEqual(["/auth/stepup"]);
    expect(calls.some((c) => c.init?.method === "POST")).toBe(false);
    const saved = JSON.parse(sessionStorage.getItem(`${STORAGE_PREFIX}lote.jsonl`) ?? "null");
    expect(saved).toEqual({ sha: SHA, decisions: ["skipped", "confirmed"] });
  });

  it("restaura decisões guardadas só se o SHA do lote for o mesmo", async () => {
    sessionStorage.setItem(`${STORAGE_PREFIX}lote.jsonl`, JSON.stringify({ sha: SHA, decisions: ["skipped", "confirmed"] }));
    stub({ "GET /v1/session": { body: SESSION }, "GET /v1/curation/drafts": { body: DRAFTS } });
    open();
    await screen.findByText(/lote\.jsonl/);
    const groups = screen.getAllByRole("radiogroup");
    expect((within(groups[0]!).getByLabelText("pular") as HTMLInputElement).checked).toBe(true);
    expect((within(groups[1]!).getByLabelText("confirmar") as HTMLInputElement).checked).toBe(true);
  });

  it.each([
    ["SHA diferente", { sha: "b".repeat(64), decisions: ["skipped", "confirmed"] }],
    ["decisão desconhecida", { sha: SHA, decisions: ["skipped", "aprovado"] }],
    ["contagem diferente", { sha: SHA, decisions: ["skipped"] }],
    ["lixo", "não é json"],
  ])("ignora decisões guardadas inválidas: %s", async (_label, value) => {
    sessionStorage.setItem(`${STORAGE_PREFIX}lote.jsonl`, typeof value === "string" ? value : JSON.stringify(value));
    stub({ "GET /v1/session": { body: SESSION }, "GET /v1/curation/drafts": { body: DRAFTS } });
    open();
    await screen.findByText(/lote\.jsonl/);
    expect((screen.getAllByRole("radio") as HTMLInputElement[]).every((r) => !r.checked)).toBe(true);
  });

  it("mostra o erro da API ao gravar (ex.: lote mudou)", async () => {
    stub({
      "GET /v1/session": { body: SESSION },
      "GET /v1/curation/drafts": { body: DRAFTS },
      "POST /v1/curation/review": { status: 409, body: { detail: "o rascunho mudou desde que foi exibido; recarregue" } },
    });
    open();
    await screen.findByText(/lote\.jsonl/);
    const groups = screen.getAllByRole("radiogroup");
    fireEvent.click(within(groups[0]!).getByLabelText("confirmar"));
    fireEvent.click(within(groups[1]!).getByLabelText("confirmar"));
    fireEvent.click(screen.getByRole("button", { name: /Gravar lote/ }));
    expect((await screen.findByRole("alert")).textContent).toContain("o rascunho mudou");
  });

  it("recusa resposta de rascunhos fora do contrato", async () => {
    stub({ "GET /v1/session": { body: SESSION }, "GET /v1/curation/drafts": { body: { drafts: "x" } } });
    open();
    expect((await screen.findByRole("alert")).textContent).toContain("resposta inesperada da API");
  });

  it("Sair envia POST com CSRF e volta ao estado sem sessão", async () => {
    stub({
      "GET /v1/session": { body: SESSION },
      "GET /v1/curation/drafts": { body: { drafts: [] } },
      "POST /auth/logout": { status: 204 },
    });
    open();
    expect(await screen.findByText(/Nenhum rascunho/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Sair" }));
    expect(await screen.findByRole("link", { name: "Entrar" })).toBeTruthy();
    const post = calls.find((c) => c.url === "/auth/logout");
    expect(new Headers(post?.init?.headers).get("X-CSRF-Token")).toBe(SESSION.csrf);
  });
});
