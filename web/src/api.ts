// Cliente da API `/v1`: só a mesma origem, sem credencial no JavaScript (INV-66, ADR-0022).
// Tipos espelham src/biogen/openapi.json; a checagem em tempo de execução cobre os campos usados.

export type Health = { status: string; api_version: string };

export type CultivarSummary = {
  key: string;
  variants: string[];
  samples: number;
  assemblies: number;
  runs: number;
  genotype: boolean;
  expression: boolean;
  literature: number;
  observations: number;
  brazil_program: string | null;
};
export type CultivarPage = {
  snapshot_id: string;
  total: number;
  items: CultivarSummary[];
  next_cursor: string | null;
};
export type ObservationGroup = { trait: string; unit: string; basis: string; n: number };
export type CultivarDetail = {
  key: string;
  genotype: boolean;
  expression: boolean;
  brazil_program: string | null;
  detail: {
    variants: string[];
    species: string[];
    samples: number;
    studies: string[];
    assemblies: string[];
    runs: Record<string, number>;
    literature: unknown[];
    observations: ObservationGroup[];
    comparable: unknown[];
  };
};
export type Publication = {
  id: string;
  title: string;
  year: number | null;
  venue: string | null;
  doi: string | null;
  pmid: string | null;
  source: string;
  source_url: string;
  content_license: string | null;
  license_status: string | null;
  cited_by_hypotheses: string[];
};
export type SearchHit = { rank: number; publication: string; title: string; score: number };
export type SearchResult = { snapshot_id: string; mode: string; results: SearchHit[] };
export type Evidence = {
  id: string;
  source: string;
  locator: string;
  excerpt: string;
  sha256: string;
  verified: boolean;
};
export type GraphEdge = { id: string; status: string; version: number };
export type GraphResult = {
  publication: string;
  title: string;
  edges: GraphEdge[];
  evidence: Evidence[];
};
export type GraphAnswer = {
  query: string[];
  missing_entities: string[];
  note: string;
  status: "answered" | "no_results" | "abstained";
  results: GraphResult[];
};
export type Hypothesis = {
  id: string;
  statement: string;
  class: string;
  evidence: string[];
  uncertainty: string[];
  refutation: string;
  status: string;
  reviewer: string;
  notes: string;
};
export type HypothesesData = { status: string; items: Hypothesis[] };
export type GateGroup = {
  trait: string;
  unit: string;
  basis: string;
  tissue: string; // gate v3 (ADR-0024)
  method_class: string;
  primary: boolean;
  tier: string | null; // gate v4: energia, substituto ou null (ADR-0025)
  cultivars_with_phenotype: number;
  eligible_cultivars: number;
  publications: number;
  sources: number;
  folds: number;
  cultivars_with_markers: number;
  // gate v5 (ADR-0030): painéis ligados ao grupo, referência comum e marcadores em comum
  panels: number;
  reference: string | null;
  common_markers: number;
  panel_problem: string | null; // null = painel aprovado
  cultivars_with_context: number;
  passes: boolean;
};
export type Baseline = {
  input_sha256: string;
  protocol: { version: string; min_cultivars: number; min_sources: number };
  groups: GateGroup[];
  decision: { train: boolean; outcome: string; target_tier: string | null; reasons: string[] };
};
export type Gaps = {
  summary: Record<string, number>;
  gaps: {
    genotype_without_phenotype: string[];
    traits_without_observations: string[];
    records_without_cultivar: Record<string, number>;
  };
  caveats: string[];
};
type Envelope<T> = { snapshot_id: string; data: T };

export class ApiFailure extends Error {
  readonly status: number;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
  }
}

const OFF_CONTRACT = "resposta inesperada da API";

function isObj(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function need(ok: boolean, path: string): void {
  if (!ok) throw new ApiFailure(0, `${OFF_CONTRACT} (${path})`);
}

function envelope<T>(body: unknown, path: string, check: (d: Record<string, unknown>) => boolean): T {
  need(isObj(body) && typeof body.snapshot_id === "string" && isObj(body.data), path);
  const data = (body as Envelope<Record<string, unknown>>).data;
  need(check(data), path);
  return data as T;
}

async function getJson(path: string, signal?: AbortSignal): Promise<unknown> {
  if (!path.startsWith("/v1/")) throw new Error("rota fora da API");
  const init: RequestInit = {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
    ...(signal ? { signal } : {}),
  };
  const resp = await fetch(path, init);
  if (!resp.ok) throw await failure(resp);
  return resp.json();
}

function qs(params: Record<string, string | number | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") sp.set(k, String(v));
  const s = sp.toString();
  return s ? `?${s}` : "";
}

const seg = (s: string) => encodeURIComponent(s);

export async function health(signal?: AbortSignal): Promise<Health> {
  const body = await getJson("/v1/health", signal);
  need(isObj(body) && typeof body.status === "string" && typeof body.api_version === "string", "/v1/health");
  return body as Health;
}

export async function cultivars(
  opts: { limit?: number; cursor?: string; genotype?: boolean },
  signal?: AbortSignal,
): Promise<CultivarPage> {
  const path = "/v1/cultivars";
  const body = await getJson(
    path +
      qs({
        limit: opts.limit,
        cursor: opts.cursor,
        genotype: opts.genotype === undefined ? undefined : String(opts.genotype),
      }),
    signal,
  );
  need(isObj(body) && typeof body.total === "number" && Array.isArray(body.items), path);
  return body as CultivarPage;
}

export async function cultivar(key: string, signal?: AbortSignal): Promise<CultivarDetail> {
  const body = await getJson(`/v1/cultivars/${seg(key)}`, signal);
  return envelope<CultivarDetail>(body, "/v1/cultivars/{key}", (d) => typeof d.key === "string" && isObj(d.detail));
}

export async function evidence(pubId: string, signal?: AbortSignal): Promise<Publication> {
  const body = await getJson(`/v1/evidence/${seg(pubId)}`, signal);
  return envelope<Publication>(body, "/v1/evidence/{pub_id}", (d) => typeof d.title === "string");
}

export async function search(q: string, mode: string, signal?: AbortSignal): Promise<SearchResult> {
  const path = "/v1/search";
  const body = await getJson(path + qs({ q, mode, k: 20 }), signal);
  need(isObj(body) && Array.isArray(body.results), path);
  return body as SearchResult;
}

export async function graph(entities: string[], signal?: AbortSignal): Promise<GraphAnswer> {
  const sp = new URLSearchParams();
  for (const e of entities) sp.append("entity_id", e);
  const body = await getJson(`/v1/graph?${sp.toString()}`, signal);
  return envelope<GraphAnswer>(body, "/v1/graph", (d) => Array.isArray(d.results) && typeof d.status === "string");
}

export async function hypotheses(signal?: AbortSignal): Promise<HypothesesData> {
  const body = await getJson("/v1/hypotheses", signal);
  return envelope<HypothesesData>(body, "/v1/hypotheses", (d) => Array.isArray(d.items));
}

export async function baseline(signal?: AbortSignal): Promise<Baseline> {
  const body = await getJson("/v1/baseline", signal);
  return envelope<Baseline>(
    body,
    "/v1/baseline",
    (d) => isObj(d.decision) && Array.isArray(d.groups) && typeof d.input_sha256 === "string",
  );
}

export async function gaps(signal?: AbortSignal): Promise<Gaps> {
  const body = await getJson("/v1/gaps", signal);
  return envelope<Gaps>(body, "/v1/gaps", (d) => isObj(d.gaps) && Array.isArray(d.caveats));
}

// --- Sessão e curadoria (Sprint 11, etapa 4b; INV-62..64) -------------------------------------
// O cookie de sessão é HttpOnly: o JavaScript nunca o vê. A escrita leva o token CSRF de
// `/v1/session` no cabeçalho X-CSRF-Token; o servidor também confere Origin e Sec-Fetch-Site.

export type Session = { sub: string; csrf: string; review_allowed: boolean; review_until: number | null };
export type Card = {
  drafted_by: string;
  publication: string;
  title: string | null;
  locator: string;
  cultivar: string;
  trait: string;
  value: number;
  unit: string;
  basis: string;
  method: string;
  context: Record<string, string | number>;
  excerpt: string;
  unit_excerpt: string;
  context_excerpts: Record<string, string>;
  header_excerpt: string | null;
  method_class: string | null; // esquema v2 (ADR-0024)
  tissue: string | null;
};
export type Draft =
  | { name: string; status: "valid"; draft_sha256: string; rows: number; already_recorded: number; pending: Card[] }
  | { name: string; status: "invalid"; problems: number }
  | { name: string; status: "unreadable" };
export type Decision = "confirmed" | "rejected" | "skipped";
export const DECISIONS: readonly Decision[] = ["confirmed", "rejected", "skipped"];
export type ReviewSummary = {
  draft_sha256: string;
  rows: number;
  already_recorded: number;
  confirmed: number;
  rejected: number;
  skipped: number;
  not_reviewed: number;
  inserted: number;
};

const WRITE_PATHS = new Set(["/v1/curation/review", "/auth/logout"]);

async function failure(resp: Response): Promise<ApiFailure> {
  let detail = `HTTP ${resp.status}`;
  try {
    const body = (await resp.json()) as { detail?: unknown };
    if (typeof body.detail === "string") detail = body.detail;
  } catch {
    // corpo não é JSON: mantém o status
  }
  return new ApiFailure(resp.status, detail);
}

async function post(path: string, csrf: string, body?: unknown): Promise<Response> {
  if (!WRITE_PATHS.has(path)) throw new Error("rota de escrita não permitida");
  const headers: Record<string, string> = { Accept: "application/json", "X-CSRF-Token": csrf };
  const init: RequestInit = { method: "POST", credentials: "same-origin", headers };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const resp = await fetch(path, init);
  if (!resp.ok) throw await failure(resp);
  return resp;
}

export async function session(signal?: AbortSignal): Promise<Session> {
  const body = await getJson("/v1/session", signal);
  need(
    isObj(body) &&
      typeof body.sub === "string" &&
      typeof body.csrf === "string" &&
      typeof body.review_allowed === "boolean" &&
      (body.review_until === null || typeof body.review_until === "number"),
    "/v1/session",
  );
  return body as Session;
}

function isDraft(d: unknown): d is Draft {
  if (!isObj(d) || typeof d.name !== "string") return false;
  if (d.status === "unreadable") return true;
  if (d.status === "invalid") return typeof d.problems === "number";
  return (
    d.status === "valid" &&
    typeof d.draft_sha256 === "string" &&
    typeof d.rows === "number" &&
    typeof d.already_recorded === "number" &&
    Array.isArray(d.pending) &&
    d.pending.every((c) => isObj(c) && typeof c.publication === "string" && typeof c.excerpt === "string")
  );
}

export async function drafts(signal?: AbortSignal): Promise<Draft[]> {
  const body = await getJson("/v1/curation/drafts", signal);
  need(isObj(body) && Array.isArray(body.drafts) && body.drafts.every(isDraft), "/v1/curation/drafts");
  return (body as { drafts: Draft[] }).drafts;
}

export async function review(
  csrf: string,
  req: { draft: string; draft_sha256: string; decisions: Decision[] },
): Promise<ReviewSummary> {
  const body: unknown = await (await post("/v1/curation/review", csrf, req)).json();
  need(isObj(body) && typeof body.inserted === "number" && typeof body.confirmed === "number", "/v1/curation/review");
  return body as ReviewSummary;
}

export async function logout(csrf: string): Promise<void> {
  await post("/auth/logout", csrf);
}