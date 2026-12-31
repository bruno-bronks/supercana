import { useMemo, useState, type FormEvent } from "react";
import * as api from "./api";
import { build, layout, MAX_NODES, type GNode } from "./graph";
import { href, MODES, type Route } from "./route";
import { Status } from "./Status";
import { useApi } from "./useApi";

const MODE_LABEL: Record<string, string> = { hybrid: "híbrida", lexical: "lexical", vector: "vetorial" };
const yes = (b: boolean) => (b ? "sim" : "não");

function go(route: Route) {
  window.location.hash = href(route);
}

export function Inicio() {
  const load = useApi("health", api.health);
  return (
    <section aria-labelledby="t-inicio">
      <h2 id="t-inicio">Início</h2>
      <Status load={load}>
        {(h) => (
          <p role="status">
            API {h.status}, versão {h.api_version}
          </p>
        )}
      </Status>
      <p>
        Consulta somente leitura do instantâneo local: publicações, cultivares, grafo de menções,
        decisão do gate de treino e hipóteses. A revisão de curadoria exige login e confirmação com
        passkey.
      </p>
    </section>
  );
}

export function Busca({ q, mode }: { q: string; mode: string }) {
  const [text, setText] = useState(q);
  const [m, setM] = useState(mode);
  const load = useApi(`busca|${q}|${mode}`, q.trim() ? (s) => api.search(q, mode, s) : null);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    go({ name: "busca", q: text.trim(), mode: m });
  };
  return (
    <section aria-labelledby="t-busca">
      <h2 id="t-busca">Busca em publicações</h2>
      <form role="search" onSubmit={submit}>
        <label>
          Termos <input type="search" value={text} onChange={(e) => setText(e.target.value)} maxLength={500} />
        </label>
        <label>
          Modo{" "}
          <select value={m} onChange={(e) => setM(e.target.value)}>
            {MODES.map((x) => (
              <option key={x} value={x}>
                {MODE_LABEL[x]}
              </option>
            ))}
          </select>
        </label>
        <button type="submit">Buscar</button>
      </form>
      <Status load={load}>
        {(r) =>
          r.results.length === 0 ? (
            <p>Nenhuma publicação encontrada.</p>
          ) : (
            <ol className="resultados">
              {r.results.map((h) => (
                <li key={h.publication}>
                  <a href={href({ name: "publicacao", id: h.publication })}>{h.title}</a>{" "}
                  <span className="meta">
                    {h.publication} · escore {h.score.toFixed(4)}
                  </span>
                </li>
              ))}
            </ol>
          )
        }
      </Status>
    </section>
  );
}

export function Cultivares({ cursor, genotype }: { cursor: string; genotype: "" | "true" | "false" }) {
  const load = useApi(`cultivares|${cursor}|${genotype}`, (s) =>
    api.cultivars(
      {
        limit: 50,
        ...(cursor ? { cursor } : {}),
        ...(genotype ? { genotype: genotype === "true" } : {}),
      },
      s,
    ),
  );
  return (
    <section aria-labelledby="t-cultivares">
      <h2 id="t-cultivares">Cultivares</h2>
      <label>
        Genótipo{" "}
        <select
          value={genotype}
          onChange={(e) =>
            go({ name: "cultivares", cursor: "", genotype: e.target.value as "" | "true" | "false" })
          }
        >
          <option value="">todos</option>
          <option value="true">com genótipo</option>
          <option value="false">sem genótipo</option>
        </select>
      </label>
      <Status load={load}>
        {(page) => (
          <>
            <p>{page.total} cultivares no filtro.</p>
            <table>
              <caption>Cultivares do instantâneo {page.snapshot_id.slice(0, 12)}</caption>
              <thead>
                <tr>
                  <th scope="col">Cultivar</th>
                  <th scope="col">Genótipo</th>
                  <th scope="col">Expressão</th>
                  <th scope="col">Amostras</th>
                  <th scope="col">Medidas</th>
                  <th scope="col">Programa</th>
                </tr>
              </thead>
              <tbody>
                {page.items.map((c) => (
                  <tr key={c.key}>
                    <th scope="row">
                      <a href={href({ name: "cultivar", key: c.key })}>{c.key}</a>
                    </th>
                    <td>{yes(c.genotype)}</td>
                    <td>{yes(c.expression)}</td>
                    <td>{c.samples}</td>
                    <td>{c.observations}</td>
                    <td>{c.brazil_program ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <nav aria-label="Páginas">
              {cursor && <a href={href({ name: "cultivares", cursor: "", genotype })}>Primeira página</a>}{" "}
              {page.next_cursor && (
                <a href={href({ name: "cultivares", cursor: page.next_cursor, genotype })}>Próxima página</a>
              )}
            </nav>
          </>
        )}
      </Status>
    </section>
  );
}

export function Cultivar({ cultivarKey }: { cultivarKey: string }) {
  const load = useApi(`cultivar|${cultivarKey}`, (s) => api.cultivar(cultivarKey, s));
  return (
    <section aria-labelledby="t-cultivar">
      <h2 id="t-cultivar">Cultivar {cultivarKey}</h2>
      <Status load={load}>
        {(c) => (
          <>
            <dl>
              <dt>Grafias</dt>
              <dd>{c.detail.variants.join(", ") || "—"}</dd>
              <dt>Espécie (ENA)</dt>
              <dd>{c.detail.species.join(", ") || "—"}</dd>
              <dt>Genótipo / expressão</dt>
              <dd>
                {yes(c.genotype)} / {yes(c.expression)}
              </dd>
              <dt>Amostras</dt>
              <dd>{c.detail.samples}</dd>
              <dt>Estudos</dt>
              <dd>{c.detail.studies.join(", ") || "—"}</dd>
              <dt>Montagens</dt>
              <dd>{c.detail.assemblies.join(", ") || "—"}</dd>
              <dt>Programa</dt>
              <dd>{c.brazil_program ?? "—"}</dd>
            </dl>
            <h3>Corridas de sequenciamento</h3>
            {Object.keys(c.detail.runs).length === 0 ? (
              <p>Nenhuma corrida.</p>
            ) : (
              <ul>
                {Object.entries(c.detail.runs).map(([k, n]) => (
                  <li key={k}>
                    {k}: {n}
                  </li>
                ))}
              </ul>
            )}
            <h3>Medidas verificadas</h3>
            {c.detail.observations.length === 0 ? (
              <p>Nenhuma medida verificada para esta cultivar.</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th scope="col">Característica</th>
                    <th scope="col">Unidade</th>
                    <th scope="col">Base</th>
                    <th scope="col">Observações</th>
                  </tr>
                </thead>
                <tbody>
                  {c.detail.observations.map((o) => (
                    <tr key={`${o.trait}|${o.unit}|${o.basis}`}>
                      <td>{o.trait}</td>
                      <td>{o.unit}</td>
                      <td>{o.basis === "dry" ? "seca" : o.basis === "fresh" ? "fresca" : o.basis}</td>
                      <td>{o.n}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p className="nota">
              A API entrega as medidas agregadas por característica; o trecho literal e o revisor
              ficam no inventário local.
            </p>
          </>
        )}
      </Status>
    </section>
  );
}

export function Publicacao({ id }: { id: string }) {
  const load = useApi(`pub|${id}`, (s) => api.evidence(id, s));
  return (
    <section aria-labelledby="t-pub">
      <h2 id="t-pub">Publicação</h2>
      <Status load={load}>
        {(p) => (
          <dl>
            <dt>Título</dt>
            <dd>{p.title}</dd>
            <dt>Ano</dt>
            <dd>{p.year ?? "—"}</dd>
            <dt>Veículo</dt>
            <dd>{p.venue ?? "—"}</dd>
            <dt>DOI</dt>
            <dd>{p.doi ?? "—"}</dd>
            <dt>Fonte</dt>
            <dd>
              {p.source} — {p.source_url}
            </dd>
            <dt>Licença do conteúdo</dt>
            <dd>{p.content_license ?? p.license_status ?? "desconhecida"}</dd>
            <dt>Citada por hipóteses</dt>
            <dd>{p.cited_by_hypotheses.join(", ") || "nenhuma"}</dd>
          </dl>
        )}
      </Status>
    </section>
  );
}

const W = 760;
const H = 480;

function GraphSvg({ answer }: { answer: api.GraphAnswer }) {
  const g = useMemo(() => layout(build(answer), W, H), [answer]);
  const [sel, setSel] = useState<GNode | null>(null);
  const pos = (n: unknown) => n as GNode;
  return (
    <>
      {g.truncated > 0 && (
        <p role="note">
          Mostrando {MAX_NODES} nós; {g.truncated} publicações ficaram de fora do desenho (estão na lista).
        </p>
      )}
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Grafo com ${g.nodes.length} nós e ${g.links.length} arestas`}>
        {g.links.map((l) => (
          <line
            key={l.id}
            x1={pos(l.source).x}
            y1={pos(l.source).y}
            x2={pos(l.target).x}
            y2={pos(l.target).y}
            className={`aresta ${l.status}`}
          />
        ))}
        {g.nodes.map((n) => (
          <g
            key={n.id}
            transform={`translate(${n.x ?? 0},${n.y ?? 0})`}
            className={`no ${n.kind}${sel?.id === n.id ? " sel" : ""}`}
            tabIndex={0}
            role="button"
            aria-label={`${n.kind === "entity" ? "Entidade" : "Publicação"}: ${n.label}`}
            onClick={() => setSel(n)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                setSel(n);
              }
            }}
          >
            <circle r={n.kind === "entity" ? 14 : 9} />
            <text y={-16}>{n.label.length > 32 ? `${n.label.slice(0, 31)}…` : n.label}</text>
          </g>
        ))}
      </svg>
      {sel && (
        <p role="status">
          Selecionado: {sel.label}{" "}
          {sel.kind === "publication" && <a href={href({ name: "publicacao", id: sel.id })}>abrir publicação</a>}
        </p>
      )}
    </>
  );
}

export function Grafo({ entities }: { entities: string[] }) {
  const [text, setText] = useState(entities.join(", "));
  const load = useApi(`grafo|${entities.join("\u0000")}`, entities.length ? (s) => api.graph(entities, s) : null);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const list = text
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean)
      .slice(0, 5);
    go({ name: "grafo", entities: list });
  };
  return (
    <section aria-labelledby="t-grafo">
      <h2 id="t-grafo">Grafo de menções</h2>
      <form onSubmit={submit}>
        <label>
          Entidades (até 5, separadas por vírgula){" "}
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="trait:biomass" maxLength={1100} />
        </label>
        <button type="submit">Consultar</button>
      </form>
      <Status load={load}>
        {(a) => (
          <>
            <p className="nota">{a.note}</p>
            {a.missing_entities.length > 0 && <p>Entidades não encontradas: {a.missing_entities.join(", ")}</p>}
            {a.status !== "answered" ? (
              <p>{a.status === "abstained" ? "Sem base para responder (abstenção)." : "Nenhum resultado."}</p>
            ) : (
              <>
                <GraphSvg answer={a} />
                <h3>Lista (alternativa ao desenho)</h3>
                <ul>
                  {a.results.map((r) => (
                    <li key={r.publication}>
                      <a href={href({ name: "publicacao", id: r.publication })}>{r.title}</a>
                      <ul>
                        {r.evidence.map((ev) => (
                          <li key={ev.id}>
                            Trecho ({ev.locator}, {ev.verified ? "hash conferido" : "hash não conferido"}):{" "}
                            <q>{ev.excerpt}</q>
                          </li>
                        ))}
                        {r.edges.map((ed) => (
                          <li key={ed.id}>
                            Aresta {ed.id} — {ed.status === "proposed" ? "proposta, não revisada" : ed.status}
                          </li>
                        ))}
                      </ul>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
      </Status>
    </section>
  );
}

export function Gate() {
  const base = useApi("baseline", api.baseline);
  const gap = useApi("gaps", api.gaps);
  return (
    <section aria-labelledby="t-gate">
      <h2 id="t-gate">Gate de treino e lacunas</h2>
      <Status load={base}>
        {(b) => (
          <>
            <p className={b.decision.train ? "decisao treinar" : "decisao nao-treinar"}>
              Decisão (protocolo v{b.protocol.version}): <strong>{b.decision.outcome}</strong>
            </p>
            {b.decision.target_tier && <p>Nível do alvo que passou: {b.decision.target_tier}</p>}
            <h3>Razões</h3>
            <ul>
              {b.decision.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
            <table>
              <caption>Grupos-alvo (mínimo {b.protocol.min_cultivars} cultivares e {b.protocol.min_sources} fontes independentes)</caption>
              <thead>
                <tr>
                  <th scope="col">Característica</th>
                  <th scope="col">Nível</th>
                  <th scope="col">Cultivares elegíveis</th>
                  <th scope="col">Publicações</th>
                  <th scope="col">Fontes</th>
                  <th scope="col">Dobras</th>
                  <th scope="col">Com marcadores</th>
                  <th scope="col">Painéis</th>
                  <th scope="col">Marcadores comuns</th>
                  <th scope="col">Painel</th>
                  <th scope="col">Com contexto</th>
                  <th scope="col">Passa</th>
                </tr>
              </thead>
              <tbody>
                {b.groups.map((g) => (
                  <tr key={`${g.trait}|${g.unit}|${g.basis}|${g.tissue}|${g.method_class}`}>
                    <th scope="row">
                      {g.trait} ({g.unit}, {g.basis}, {g.tissue}, {g.method_class})
                    </th>
                    <td>{g.tier ?? "—"}</td>
                    <td>{g.eligible_cultivars}</td>
                    <td>{g.publications}</td>
                    <td>{g.sources}</td>
                    <td>{g.folds}</td>
                    <td>{g.cultivars_with_markers}</td>
                    <td>{g.panels}</td>
                    <td>{g.reference === null ? g.common_markers : `${g.reference}: ${g.common_markers}`}</td>
                    <td>{g.panel_problem ?? "aprovado"}</td>
                    <td>{g.cultivars_with_context}</td>
                    <td>{yes(g.passes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="meta">Entradas: {b.input_sha256.slice(0, 12)}…</p>
          </>
        )}
      </Status>
      <h3>Lacunas</h3>
      <Status load={gap}>
        {(g) => (
          <>
            <p>
              Cultivares com genótipo e sem fenótipo: {g.gaps.genotype_without_phenotype.length}
            </p>
            <p>Características sem observação: {g.gaps.traits_without_observations.join(", ") || "nenhuma"}</p>
            <ul>
              {g.caveats.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          </>
        )}
      </Status>
    </section>
  );
}

const STATUS_LABEL: Record<string, string> = {
  proposed: "proposta",
  "reviewed-ia": "revisada por IA",
  accepted: "aceita",
  rejected: "rejeitada",
};

export function Hipoteses() {
  const load = useApi("hipoteses", api.hypotheses);
  return (
    <section aria-labelledby="t-hip">
      <h2 id="t-hip">Hipóteses</h2>
      <Status load={load}>
        {(d) =>
          d.items.length === 0 ? (
            <p>Nenhuma hipótese registrada.</p>
          ) : (
            <ul className="hipoteses">
              {d.items.map((h) => (
                <li key={h.id}>
                  <h3>
                    {h.id} — {h.class}
                  </h3>
                  <p>{h.statement}</p>
                  <p className="meta">
                    Situação: {STATUS_LABEL[h.status] ?? h.status}; revisor: {h.reviewer}
                  </p>
                  {h.uncertainty.length > 0 && <p>Incerteza: {h.uncertainty.join("; ")}</p>}
                  <p>Refutação: {h.refutation}</p>
                  <p>
                    Evidência:{" "}
                    {h.evidence.map((e, i) => (
                      <span key={e}>
                        {i > 0 && ", "}
                        <a href={href({ name: "publicacao", id: e })}>{e}</a>
                      </span>
                    ))}
                  </p>
                </li>
              ))}
            </ul>
          )
        }
      </Status>
    </section>
  );
}
