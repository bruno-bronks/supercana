// Navegação por fragmento (`#/...`): o servidor só entrega caminhos exatos do build, então a
// interface nunca depende de reescrita de URL no servidor.

export type Route =
  | { name: "inicio" }
  | { name: "busca"; q: string; mode: string }
  | { name: "cultivares"; cursor: string; genotype: "" | "true" | "false" }
  | { name: "cultivar"; key: string }
  | { name: "publicacao"; id: string }
  | { name: "grafo"; entities: string[] }
  | { name: "gate" }
  | { name: "hipoteses" }
  | { name: "curadoria" }
  | { name: "desconhecida" };

export const MODES = ["hybrid", "lexical", "vector"] as const;

function decode(s: string): string | null {
  try {
    return decodeURIComponent(s);
  } catch {
    return null;
  }
}

export function parse(hash: string): Route {
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  const [pathPart = "", query = ""] = raw.split("?", 2);
  const params = new URLSearchParams(query);
  const parts = pathPart.split("/").filter(Boolean);
  const [head, arg, extra] = parts;
  if (extra !== undefined) return { name: "desconhecida" };
  switch (head) {
    case undefined:
      return { name: "inicio" };
    case "busca": {
      const mode = params.get("modo") ?? "hybrid";
      return arg ? { name: "desconhecida" } : {
        name: "busca",
        q: params.get("q") ?? "",
        mode: (MODES as readonly string[]).includes(mode) ? mode : "hybrid",
      };
    }
    case "cultivares": {
      const g = params.get("genotipo") ?? "";
      return arg ? { name: "desconhecida" } : {
        name: "cultivares",
        cursor: params.get("cursor") ?? "",
        genotype: g === "true" || g === "false" ? g : "",
      };
    }
    case "cultivar":
    case "publicacao": {
      const value = arg === undefined ? null : decode(arg);
      if (!value) return { name: "desconhecida" };
      return head === "cultivar" ? { name: "cultivar", key: value } : { name: "publicacao", id: value };
    }
    case "grafo":
      return arg ? { name: "desconhecida" } : {
        name: "grafo",
        entities: params.getAll("e").filter((e) => e.trim() !== "").slice(0, 5),
      };
    case "gate":
    case "hipoteses":
    case "curadoria":
      return arg ? { name: "desconhecida" } : { name: head };
    default:
      return { name: "desconhecida" };
  }
}

export function href(route: Route): string {
  const p = (o: Record<string, string>) => {
    const s = new URLSearchParams(Object.entries(o).filter(([, v]) => v !== "")).toString();
    return s ? `?${s}` : "";
  };
  switch (route.name) {
    case "inicio":
    case "desconhecida":
      return "#/";
    case "busca":
      return `#/busca${p({ q: route.q, modo: route.mode === "hybrid" ? "" : route.mode })}`;
    case "cultivares":
      return `#/cultivares${p({ cursor: route.cursor, genotipo: route.genotype })}`;
    case "cultivar":
      return `#/cultivar/${encodeURIComponent(route.key)}`;
    case "publicacao":
      return `#/publicacao/${encodeURIComponent(route.id)}`;
    case "grafo": {
      const sp = new URLSearchParams();
      for (const e of route.entities) sp.append("e", e);
      const s = sp.toString();
      return `#/grafo${s ? `?${s}` : ""}`;
    }
    case "gate":
    case "hipoteses":
    case "curadoria":
      return `#/${route.name}`;
  }
}
