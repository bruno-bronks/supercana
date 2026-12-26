import { describe, expect, it } from "vitest";
import { href, parse, type Route } from "./route";

describe("parse", () => {
  it.each<[string, Route]>([
    ["", { name: "inicio" }],
    ["#/", { name: "inicio" }],
    ["#/busca?q=biomass", { name: "busca", q: "biomass", mode: "hybrid" }],
    ["#/busca?q=x&modo=lexical", { name: "busca", q: "x", mode: "lexical" }],
    ["#/busca?modo=evil", { name: "busca", q: "", mode: "hybrid" }],
    ["#/cultivares?genotipo=true&cursor=UjU3MA", { name: "cultivares", cursor: "UjU3MA", genotype: "true" }],
    ["#/cultivares?genotipo=talvez", { name: "cultivares", cursor: "", genotype: "" }],
    ["#/cultivar/R570", { name: "cultivar", key: "R570" }],
    ["#/publicacao/pub%3Adoi%3A10.1%2Fa", { name: "publicacao", id: "pub:doi:10.1/a" }],
    ["#/grafo?e=trait:biomass&e=&e=b", { name: "grafo", entities: ["trait:biomass", "b"] }],
    ["#/gate", { name: "gate" }],
    ["#/hipoteses", { name: "hipoteses" }],
    ["#/curadoria", { name: "curadoria" }],
  ])("%s", (hash, route) => {
    expect(parse(hash)).toEqual(route);
  });

  it.each(["#/nada", "#/cultivar", "#/cultivar/%E0%A4%A", "#/cultivar/a/b", "#/gate/x", "#/curadoria/x", "#/busca/x", "#javascript:alert(1)"])(
    "rota desconhecida: %s",
    (hash) => {
      expect(parse(hash).name).toBe("desconhecida");
    },
  );

  it("grafo aceita no máximo 5 entidades", () => {
    const r = parse(`#/grafo?${Array.from({ length: 8 }, (_, i) => `e=t${i}`).join("&")}`);
    expect(r).toEqual({ name: "grafo", entities: ["t0", "t1", "t2", "t3", "t4"] });
  });
});

describe("href", () => {
  const routes: Route[] = [
    { name: "inicio" },
    { name: "busca", q: "cana & biomassa", mode: "vector" },
    { name: "busca", q: "", mode: "hybrid" },
    { name: "cultivares", cursor: "abc", genotype: "false" },
    { name: "cultivar", key: "SP80/3280" },
    { name: "publicacao", id: "pub:doi:10.1/a?b#c" },
    { name: "grafo", entities: ["trait:biomass", "x y"] },
    { name: "gate" },
    { name: "hipoteses" },
    { name: "curadoria" },
  ];
  it.each(routes)("ida e volta: %j", (route) => {
    expect(parse(href(route))).toEqual(route);
  });

  it("sempre começa com #/ (nunca vira URL externa)", () => {
    for (const r of routes) expect(href(r).startsWith("#/")).toBe(true);
  });
});
