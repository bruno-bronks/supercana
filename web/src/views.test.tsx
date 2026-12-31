import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

type Reply = { status?: number; body: unknown };
const SNAP = "ae750790dfe962dc32d4e708e762b734";
const HOSTILE = '<img src=x onerror="alert(1)">';

const routes: Record<string, Reply> = {
  "/v1/health": { body: { status: "ok", api_version: "1" } },
  "/v1/search": {
    body: { snapshot_id: SNAP, mode: "hybrid", results: [{ rank: 1, publication: "pub:doi:10.1/a", title: `Biomassa ${HOSTILE}`, score: 0.0328 }] },
  },
  "/v1/cultivars/R570": {
    body: {
      snapshot_id: SNAP,
      data: {
        key: "R570",
        genotype: true,
        expression: false,
        brazil_program: null,
        detail: {
          variants: ["R 570"],
          species: ["Saccharum hybrid cultivar"],
          samples: 2,
          studies: ["PRJEB1"],
          assemblies: ["GCA_000000000"],
          runs: { "WGS (GENOMIC)": 1 },
          literature: [],
          observations: [{ trait: "trait:biomass", unit: "t/ha", basis: "dry", n: 2 }],
          comparable: [],
        },
      },
    },
  },
  "/v1/cultivars": {
    body: {
      snapshot_id: SNAP,
      total: 4,
      items: [
        { key: "R570", variants: ["X"], samples: 2, assemblies: 1, runs: 1, genotype: true, expression: false, literature: 0, observations: 0, brazil_program: null },
      ],
      next_cursor: "UjU3MA",
    },
  },
  "/v1/evidence/pub%3Adoi%3A10.1%2Fa": {
    body: {
      snapshot_id: SNAP,
      data: {
        id: "pub:doi:10.1/a", title: "Energy cane biomass", year: 2020, venue: null, work_type: null, doi: "10.1/a",
        pmid: null, openalex_id: null, source: "openalex", source_url: "https://api.openalex.org/works/W1",
        content_license: null, license_status: "unknown", metadata_license: "CC0", is_oa: 1, raw_sha256: "ab",
        cited_by_hypotheses: ["H-001"],
      },
    },
  },
  "/v1/graph": {
    body: {
      snapshot_id: SNAP,
      data: {
        query: ["trait:biomass"],
        missing_entities: [],
        note: "MENTIONS não é evidência de associação.",
        status: "answered",
        results: [
          {
            publication: "pub:doi:10.1/a",
            title: "Energy cane biomass",
            edges: [{ id: "pub:doi:10.1/a|MENTIONS|trait:biomass", status: "proposed", version: 1 }],
            evidence: [{ id: "ev1", source: "https://doi.org/10.1/a", locator: "title", excerpt: `Energy ${HOSTILE}`, sha256: "bd", verified: true }],
          },
        ],
      },
    },
  },
  "/v1/baseline": {
    body: {
      snapshot_id: SNAP,
      data: {
        protocol: { version: "5", min_cultivars: 30, min_sources: 3 },
        input_sha256: "892a6c5ca10f0000",
        groups: [
          { trait: "trait:biomass", unit: "t/ha/yr", basis: "dry", tissue: "aboveground", method_class: "plot-harvest", primary: true, tier: "energia", cultivars_with_phenotype: 0, eligible_cultivars: 0, publications: 0, sources: 0, folds: 0, cultivars_with_markers: 0, panels: 0, reference: null, common_markers: 0, panel_problem: "nenhum painel ligado", cultivars_with_context: 0, passes: false },
          { trait: "trait:biomass", unit: "t/ha/yr", basis: "dry", tissue: "aboveground", method_class: "component-sum", primary: true, tier: "energia", cultivars_with_phenotype: 0, eligible_cultivars: 0, publications: 0, sources: 0, folds: 0, cultivars_with_markers: 0, panels: 0, reference: null, common_markers: 0, panel_problem: "nenhum painel ligado", cultivars_with_context: 0, passes: false },
          { trait: "trait:cane-yield", unit: "t/ha", basis: "fresh", tissue: "stalk", method_class: "plot-weighing", primary: false, tier: "substituto", cultivars_with_phenotype: 0, eligible_cultivars: 0, publications: 0, sources: 0, folds: 0, cultivars_with_markers: 1, panels: 2, reference: "R570 1", common_markers: 4, panel_problem: "4/1000 marcadores comuns", cultivars_with_context: 0, passes: false },
          { trait: "trait:lignin", unit: "%", basis: "dry", tissue: "stalk", method_class: "detergent", primary: false, tier: null, cultivars_with_phenotype: 1, eligible_cultivars: 0, publications: 1, sources: 1, folds: 0, cultivars_with_markers: 0, panels: 0, reference: null, common_markers: 0, panel_problem: "nenhum painel ligado", cultivars_with_context: 0, passes: false },
        ],
        decision: { train: false, outcome: "não treinar", target_tier: null, reasons: ["trait:biomass (t/ha/yr, dry, aboveground, plot-harvest): 0/30 cultivares"] },
      },
    },
  },
  "/v1/gaps": {
    body: {
      snapshot_id: SNAP,
      data: {
        summary: { named_cultivars: 4 },
        gaps: { genotype_without_phenotype: ["R570", "SP803280"], traits_without_observations: ["trait:biomass"], records_without_cultivar: { sample: 7 } },
        caveats: ["Mesmo nome de cultivar não garante o mesmo material genético."],
      },
    },
  },
  "/v1/hypotheses": {
    body: {
      snapshot_id: SNAP,
      data: {
        status: "válido",
        items: [
          { id: "H-001", statement: "Teste <b>sintético</b> & enunciado", class: "documentado", evidence: ["pub:doi:10.1/a"], uncertainty: ["só título"], refutation: "r", status: "proposed", reviewer: "none", notes: "" },
        ],
      },
    },
  },
};

let calls: string[] = [];

function stub(overrides: Record<string, Reply> = {}) {
  calls = [];
  const table = { ...routes, ...overrides };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string) => {
      calls.push(input);
      const path = input.split("?")[0]!;
      const reply = table[path] ?? { status: 404, body: { detail: "rota não encontrada" } };
      return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 });
    }),
  );
}

function open(hash: string) {
  window.location.hash = hash;
  return render(<App />);
}

beforeEach(() => stub());
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("navegação", () => {
  it("menu marca a seção atual e rota desconhecida avisa", async () => {
    open("#/hipoteses");
    expect(screen.getByRole("link", { name: "Hipóteses" }).getAttribute("aria-current")).toBe("page");
    cleanup();
    calls = [];
    open("#/nao-existe");
    expect(screen.getByRole("heading", { name: "Página não encontrada" })).toBeTruthy();
    expect(calls).toEqual([]);
  });
});

describe("busca", () => {
  it("sem termos não chama a API", () => {
    open("#/busca");
    expect(calls).toEqual([]);
  });

  it("resultados com link para a publicação; título hostil é texto", async () => {
    const { container } = open("#/busca?q=biomass&modo=lexical");
    const link = await screen.findByRole("link", { name: /Biomassa/ });
    expect(link.getAttribute("href")).toBe("#/publicacao/pub%3Adoi%3A10.1%2Fa");
    expect(link.textContent).toContain("<img src=x");
    expect(container.querySelector("img")).toBeNull();
    expect(calls[0]).toBe("/v1/search?q=biomass&mode=lexical&k=20");
  });

  it("enviar o formulário muda o fragmento", () => {
    open("#/busca");
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: " cana " } });
    fireEvent.submit(screen.getByRole("search"));
    expect(window.location.hash).toBe("#/busca?q=cana");
  });

  it("sem resultados diz isso, sem inventar", async () => {
    stub({ "/v1/search": { body: { snapshot_id: SNAP, mode: "hybrid", results: [] } } });
    open("#/busca?q=zzz");
    expect(await screen.findByText("Nenhuma publicação encontrada.")).toBeTruthy();
  });
});

describe("cultivares", () => {
  it("tabela, total e próxima página", async () => {
    open("#/cultivares?genotipo=true");
    expect(await screen.findByText("4 cultivares no filtro.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "R570" }).getAttribute("href")).toBe("#/cultivar/R570");
    expect(screen.getByRole("link", { name: "Próxima página" }).getAttribute("href")).toBe(
      "#/cultivares?cursor=UjU3MA&genotipo=true",
    );
    expect(calls[0]).toBe("/v1/cultivars?limit=50&genotype=true");
  });

  it("detalhe com medidas agregadas", async () => {
    open("#/cultivar/R570");
    const table = await screen.findByRole("table");
    expect(within(table).getByText("trait:biomass")).toBeTruthy();
    expect(within(table).getByText("seca")).toBeTruthy();
    expect(screen.getByText("WGS (GENOMIC): 1")).toBeTruthy();
  });

  it("cultivar inexistente mostra o erro da API", async () => {
    open("#/cultivar/ZZZ");
    expect((await screen.findByRole("alert")).textContent).toContain("rota não encontrada");
  });
});

describe("publicação", () => {
  it("metadados e hipóteses que a citam", async () => {
    open("#/publicacao/pub%3Adoi%3A10.1%2Fa");
    expect(await screen.findByText("Energy cane biomass")).toBeTruthy();
    expect(screen.getByText("H-001")).toBeTruthy();
    expect(screen.getByText("unknown")).toBeTruthy();
  });
});

describe("grafo", () => {
  it("SVG com nós acessíveis por teclado e lista alternativa", async () => {
    const { container } = open("#/grafo?e=trait:biomass");
    const svg = await screen.findByRole("img", { name: "Grafo com 2 nós e 1 arestas" });
    expect(svg.querySelectorAll("line")).toHaveLength(1);
    const node = screen.getByRole("button", { name: "Publicação: Energy cane biomass" });
    fireEvent.keyDown(node, { key: "Enter" });
    expect(screen.getByRole("link", { name: "abrir publicação" }).getAttribute("href")).toBe(
      "#/publicacao/pub%3Adoi%3A10.1%2Fa",
    );
    expect(screen.getByText(/proposta, não revisada/)).toBeTruthy();
    expect(screen.getByText("MENTIONS não é evidência de associação.")).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
    expect(calls[0]).toBe("/v1/graph?entity_id=trait%3Abiomass");
  });

  it("abstenção não desenha nada", async () => {
    stub({
      "/v1/graph": {
        body: { snapshot_id: SNAP, data: { query: ["x"], missing_entities: ["x"], note: "n", status: "abstained", results: [] } },
      },
    });
    open("#/grafo?e=x");
    expect(await screen.findByText("Sem base para responder (abstenção).")).toBeTruthy();
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("Entidades não encontradas: x")).toBeTruthy();
  });

  it("grafo não construído: erro 503 da API visível", async () => {
    stub({ "/v1/graph": { status: 503, body: { detail: "grafo não construído (biogen kg build)" } } });
    open("#/grafo?e=trait:biomass");
    expect((await screen.findByRole("alert")).textContent).toContain("grafo não construído");
  });
});

describe("gate", () => {
  it("decisão, razões, grupos e lacunas vêm da API", async () => {
    open("#/gate");
    expect(await screen.findByText("não treinar")).toBeTruthy();
    expect(screen.getByText("trait:biomass (t/ha/yr, dry, aboveground, plot-harvest): 0/30 cultivares")).toBeTruthy();
    expect(screen.getByText("trait:biomass (t/ha/yr, dry, aboveground, component-sum)")).toBeTruthy();
    // gate v4: coluna de nível (energia, substituto, ou traço para grupo fora dos alvos)
    expect(screen.getByRole("columnheader", { name: "Nível" })).toBeTruthy();
    const row = (name: string) => screen.getByRole("rowheader", { name }).closest("tr")!;
    expect(within(row("trait:cane-yield (t/ha, fresh, stalk, plot-weighing)")).getByText("substituto")).toBeTruthy();
    expect(within(row("trait:lignin (%, dry, stalk, detergent)")).getByText("—")).toBeTruthy();
    expect(screen.getAllByText("energia")).toHaveLength(2);
    // gate v5: painéis ligados, marcadores comuns e o problema do painel (ADR-0030)
    for (const name of ["Painéis", "Marcadores comuns", "Painel"]) {
      expect(screen.getByRole("columnheader", { name })).toBeTruthy();
    }
    const cane = within(row("trait:cane-yield (t/ha, fresh, stalk, plot-weighing)"));
    expect(cane.getByText("2")).toBeTruthy(); // dois painéis, uma cultivar marcada
    expect(cane.getByText("R570 1: 4")).toBeTruthy();
    expect(cane.getByText("4/1000 marcadores comuns")).toBeTruthy();
    expect(within(row("trait:lignin (%, dry, stalk, detergent)")).getByText("nenhum painel ligado")).toBeTruthy();
    expect(screen.queryByText(/Nível do alvo que passou/)).toBeNull();
    expect(await screen.findByText("Cultivares com genótipo e sem fenótipo: 2")).toBeTruthy();
    expect(screen.getByText("Entradas: 892a6c5ca10f…")).toBeTruthy();
  });
});

describe("hipóteses", () => {
  it("enunciado com HTML aparece como texto (INV-66)", async () => {
    const { container } = open("#/hipoteses");
    expect(await screen.findByText("Teste <b>sintético</b> & enunciado")).toBeTruthy();
    expect(container.querySelector("b")).toBeNull();
    expect(screen.getByText(/Situação: proposta; revisor: none/)).toBeTruthy();
  });
});

describe("erros", () => {
  it("401 oferece o login pelo navegador", async () => {
    stub({ "/v1/hypotheses": { status: 401, body: { detail: "token portador ausente ou inválido" } } });
    open("#/hipoteses");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("token portador ausente ou inválido");
    expect(alert.textContent).toContain("login pelo navegador");
    expect(within(alert).getByRole("link", { name: "Entrar" }).getAttribute("href")).toBe("/auth/login");
  });

  it("resposta fora do contrato vira erro, não tela vazia", async () => {
    stub({ "/v1/baseline": { body: { snapshot_id: SNAP, data: { decision: "x" } } } });
    open("#/gate");
    const alerts = await screen.findAllByRole("alert");
    expect(alerts[0]!.textContent).toContain("resposta inesperada da API (/v1/baseline)");
  });
});
