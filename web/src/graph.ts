// Grafo para desenho: entidades consultadas, publicações e arestas MENTIONS da resposta da API.
// Layout de forças calculado de forma síncrona (sem animação), limitado a MAX_NODES (spec, item 7).

import { forceCenter, forceCollide, forceLink, forceManyBody, forceSimulation } from "d3-force";
import type { SimulationLinkDatum, SimulationNodeDatum } from "d3-force";
import type { GraphAnswer } from "./api";

export const MAX_NODES = 150;
// 120 iterações com resfriamento acelerado: chega ao mesmo alpha mínimo do padrão (0,001) que as
// ~300 do d3, a ~40% do custo (medido em 2026-12-24: 150 nós, ~0,4 s contra ~1,9 s nesta máquina).
export const TICKS = 120;
const ALPHA_MIN = 0.001;

export type GNode = SimulationNodeDatum & {
  id: string;
  kind: "entity" | "publication";
  label: string;
};
export type GLink = SimulationLinkDatum<GNode> & { id: string; status: string };
export type Graph = { nodes: GNode[]; links: GLink[]; truncated: number };

export function build(answer: GraphAnswer, limit = MAX_NODES): Graph {
  const nodes = new Map<string, GNode>();
  const links: GLink[] = [];
  let truncated = 0;
  for (const e of answer.query) {
    if (answer.missing_entities.includes(e)) continue;
    if (nodes.size < limit) nodes.set(e, { id: e, kind: "entity", label: e });
  }
  for (const r of answer.results) {
    if (!nodes.has(r.publication)) {
      if (nodes.size >= limit) {
        truncated += 1;
        continue;
      }
      nodes.set(r.publication, { id: r.publication, kind: "publication", label: r.title });
    }
    for (const edge of r.edges) {
      // id da aresta: "<origem>|<tipo>|<destino>"
      const [source, , target] = edge.id.split("|");
      if (source && target && nodes.has(source) && nodes.has(target)) {
        links.push({ id: edge.id, source, target, status: edge.status });
      }
    }
  }
  return { nodes: [...nodes.values()], links, truncated };
}

export function layout(g: Graph, width: number, height: number): Graph {
  const sim = forceSimulation<GNode>(g.nodes)
    .force("link", forceLink<GNode, GLink>(g.links).id((n) => n.id).distance(90))
    .force("charge", forceManyBody().strength(-220))
    .force("collide", forceCollide(26))
    .force("center", forceCenter(width / 2, height / 2))
    .alphaMin(ALPHA_MIN)
    .alphaDecay(1 - ALPHA_MIN ** (1 / TICKS))
    .stop();
  for (let i = 0; i < TICKS; i += 1) sim.tick();
  for (const n of g.nodes) {
    n.x = Math.min(width - 20, Math.max(20, n.x ?? width / 2));
    n.y = Math.min(height - 20, Math.max(20, n.y ?? height / 2));
  }
  return g;
}
