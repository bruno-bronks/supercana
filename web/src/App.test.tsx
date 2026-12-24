import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

function stubFetch(status: number, body: unknown) {
  const fn = vi.fn(async () => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("mostra o estado real de /v1/health", async () => {
    const fetchMock = stubFetch(200, { status: "ok", api_version: "1" });
    render(<App />);
    expect(await screen.findByText("API ok, versão 1")).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith("/v1/health", expect.objectContaining({ credentials: "same-origin" }));
  });

  it("mostra o erro da API em vez de inventar um estado", async () => {
    stubFetch(503, { detail: "servidor ocupado; tente de novo" });
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toBe("Erro da API: servidor ocupado; tente de novo");
  });

  it("recusa resposta fora do contrato", async () => {
    stubFetch(200, { status: 1 });
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toContain("resposta inesperada da API (/v1/health)");
  });

  it("texto vindo da API é texto, nunca HTML (INV-66)", async () => {
    stubFetch(503, { detail: '<img src=x onerror="alert(1)">' });
    const { container } = render(<App />);
    await screen.findByRole("alert");
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain("<img src=x");
  });
});
