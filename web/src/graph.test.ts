import { describe, expect, it } from "vitest";
import type { GraphAnswer } from "./api";
import { build, layout, MAX_NODES } from "./graph";

function answer(pubs: number, extra: Partial<GraphAnswer> = {}): GraphAnswer {
  return {
    query: ["trait:biomass"],
    missing_entities: [],
    note: "n",
    status: "answered",
    results: Array.from({ length: pubs }, (_, i) => ({
      publication: `pub:${i}`,
      title: `Título ${i}`,
      edges: [{ id: `pub:${i}|MENTIONS|trait:biomass`, status: "proposed", version: 1 }],
      evidence: [],
    })),
    ...extra,
  };
}

describe("build", () => {
  it("entidade, publicações e arestas da resposta", () => {
    const g = build(answer(3));
    expect(g.nodes.map((n) => n.id)).toEqual(["trait:biomass", "pub:0", "pub:1", "pub:2"]);
    expect(g.links).toHaveLength(3);
    expect(g.truncated).toBe(0);
  });

  it("limita os nós e conta o que ficou de fora", () => {
    const g = build(answer(MAX_NODES + 20));
    expect(g.nodes).toHaveLength(MAX_NODES);
    expect(g.truncated).toBe(21);
    expect(g.links).toHaveLength(MAX_NODES - 1);
  });

  it("entidade ausente não vira nó e aresta para nó inexistente é descartada", () => {
    const g = build(answer(1, { query: ["trait:biomass", "x"], missing_entities: ["x"] }));
    expect(g.nodes.map((n) => n.id)).not.toContain("x");
    const bad = answer(1);
    bad.results[0]!.edges.push({ id: "pub:0|MENTIONS|cultivar:Z", status: "proposed", version: 1 });
    bad.results[0]!.edges.push({ id: "malformada", status: "proposed", version: 1 });
    expect(build(bad).links).toHaveLength(1);
  });

  it("publicação repetida vira um nó só", () => {
    const a = answer(1);
    a.results.push({ ...a.results[0]! });
    expect(build(a).nodes).toHaveLength(2);
  });
});

describe("layout", () => {
  it("todas as posições ficam dentro da área", () => {
    const g = layout(build(answer(60)), 400, 300);
    for (const n of g.nodes) {
      expect(n.x).toBeGreaterThanOrEqual(20);
      expect(n.x).toBeLessThanOrEqual(380);
      expect(n.y).toBeGreaterThanOrEqual(20);
      expect(n.y).toBeLessThanOrEqual(280);
    }
  });

  it("150 nós em tempo razoável", () => {
    const t0 = performance.now();
    layout(build(answer(MAX_NODES - 1)), 760, 480);
    expect(performance.now() - t0).toBeLessThan(2000);
  });
});
