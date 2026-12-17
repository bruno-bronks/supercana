"""Dashboard estático (Sprint 7; RF07; INV-46).

HTML único gerado do instantâneo: busca, grafo, evidências, lacunas e custos. Sem script,
sem recurso externo; CSP autoriza só o estilo embutido, por hash. Todo texto vindo de dados
passa por `html.escape`.
"""

import base64
import hashlib
from collections import Counter
from collections.abc import Iterable, Sequence
from html import escape
from typing import Any

from biogen.snapshot import Snapshot

TOP_ENTITIES = 15
SUMMARY_LABELS = {
    "named_cultivars": "cultivares nomeadas",
    "with_genotype": "com genótipo (metadado)",
    "with_expression": "com expressão",
    "with_literature": "com literatura no catálogo",
    "with_observations": "com observação fenotípica",
    "with_comparable_pairs": "com pares comparáveis",
}
MAX_GAP_KEYS = 40
STYLE = (
    "body{font-family:system-ui,sans-serif;margin:2rem auto;max-width:72rem;padding:0 1rem;"
    "color:#1b1f23;line-height:1.45}"
    "h1{font-size:1.6rem}h2{font-size:1.2rem;border-bottom:1px solid #d0d7de;"
    "padding-bottom:.3rem;margin-top:2rem}"
    "table{border-collapse:collapse;width:100%;font-size:.9rem;margin:.5rem 0}"
    "th,td{border:1px solid #d0d7de;padding:.3rem .5rem;text-align:left;vertical-align:top}"
    "th{background:#f6f8fa}code{background:#f6f8fa;padding:0 .2rem;word-break:break-all}"
    ".note{background:#fff8c5;border:1px solid #d4a72c;padding:.5rem .8rem}"
    ".kpi{display:inline-block;margin:0 1.5rem .5rem 0}.kpi b{font-size:1.3rem;display:block}"
)


def style_hash() -> str:
    digest = hashlib.sha256(STYLE.encode("utf-8")).digest()
    return "sha256-" + base64.b64encode(digest).decode("ascii")


def csp() -> str:
    return (
        f"default-src 'none'; style-src '{style_hash()}'; img-src 'none'; "
        "base-uri 'none'; form-action 'none'"
    )


def _e(value: object) -> str:
    return escape("—" if value is None else str(value), quote=True)


def _table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    th = "".join(f"<th>{_e(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{_e(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def _kpis(items: Iterable[tuple[str, object]]) -> str:
    return "".join(f'<span class="kpi"><b>{_e(v)}</b>{_e(k)}</span>' for k, v in items)


def _search(snap: Snapshot) -> str:
    return (
        "<h2>Busca</h2>"
        f"<p>{_e(len(snap.searcher.docs))} publicações indexadas (busca híbrida local, sem "
        "LLM). Este arquivo é estático; para buscar use a CLI ou a API local:</p>"
        "<p><code>biogen search --query &quot;energy cane biomass&quot;</code><br>"
        "<code>GET /v1/search?q=energy+cane+biomass</code> (token portador em "
        "<code>Authorization</code>)</p>"
    )


def _graph(snap: Snapshot) -> str:
    if snap.graph is None:
        return "<h2>Grafo</h2><p>Grafo não construído (<code>biogen kg build</code>).</p>"
    d = snap.graph.to_dict()
    types = Counter(e["type"] for e in d["entities"])
    status = Counter(e["status"] for e in d["edges"])
    labels = {e["id"]: e["label"] for e in d["entities"]}
    kinds = {e["id"]: e["type"] for e in d["entities"]}
    mentioned = Counter(e["object"] for e in d["edges"] if kinds.get(e["object"]) != "publication")
    top = [(i, labels.get(i), kinds.get(i), n) for i, n in mentioned.most_common(TOP_ENTITIES)]
    return (
        "<h2>Grafo</h2>"
        + _kpis(
            [
                ("entidades", len(d["entities"])),
                ("arestas", len(d["edges"])),
                ("evidências", len(d["evidence"])),
                ("publicadas", len(d["published"])),
            ]
        )
        + _table(["Tipo de entidade", "Quantidade"], sorted(types.items()))
        + _table(["Status da aresta", "Quantidade"], sorted(status.items()))
        + "<p>Entidades mais mencionadas (MENTIONS indica termo no título, não associação "
        "nem causalidade):</p>" + _table(["Entidade", "Rótulo", "Tipo", "Publicações"], top)
    )


def _evidence(snap: Snapshot) -> str:
    lic = Counter(p["license_status"] for p in snap.publications.values())
    hyps = [
        (h["id"], h["class"], h["status"], h["reviewer"], h["statement"], ", ".join(h["evidence"]))
        for h in snap.hypotheses
    ]
    return (
        "<h2>Evidências e hipóteses</h2>"
        f"<p>Registro de hipóteses: <b>{_e(snap.hypotheses_status)}</b>. Nenhuma hipótese é "
        "aceita sem revisor humano.</p>"
        + _table(["ID", "Classe", "Status", "Revisor", "Enunciado", "Evidência"], hyps)
        + "<p>Publicações do catálogo por situação de licença:</p>"
        + _table(["Licença", "Publicações"], sorted(lic.items(), key=lambda x: str(x[0])))
    )


def _gaps(snap: Snapshot) -> str:
    summ = snap.report["summary"]
    gaps = snap.report["gaps"]
    no_pheno = gaps["genotype_without_phenotype"]
    shown = ", ".join(no_pheno[:MAX_GAP_KEYS]) + (" …" if len(no_pheno) > MAX_GAP_KEYS else "")
    dec = snap.baseline["decision"]
    pri = snap.priorities
    rows = [
        (r["cultivar"], r["p_top10"], r["mean_rank"], f"{r['rank_p5']}–{r['rank_p95']}")
        for r in pri["top"]
    ]
    return (
        "<h2>Lacunas</h2>"
        + _kpis([(SUMMARY_LABELS.get(k, k), v) for k, v in summ.items()])
        + f"<p>Cultivares com genótipo (metadado) e sem fenótipo: {_e(len(no_pheno))}. "
        f"Primeiras: {_e(shown)}</p>"
        + f"<p>Características sem observação: {_e(', '.join(gaps['traits_without_observations']))}"
        "</p>"
        + _table(
            ["Registros sem cultivar", "Quantidade"],
            sorted(gaps["records_without_cultivar"].items()),
        )
        + f'<p class="note">Decisão do gate de baseline: <b>{_e(dec["outcome"])}</b>.</p>'
        + "<ul>"
        + "".join(f"<li>{_e(r)}</li>" for r in dec["reasons"])
        + "</ul>"
        + f"<p>Prioridades de curadoria (top estável: {_e(', '.join(pri['stable_top']))}). "
        "Não é previsão de biomassa.</p>"
        + _table(["Cultivar", "P(top 10)", "Posto médio", "Intervalo 5–95%"], rows)
    )


def _costs(snap: Snapshot) -> str:
    m = snap.metrics
    return (
        "<h2>Custos e auditoria</h2>"
        + _kpis(
            [
                ("eventos de chamada paga", m["paid_llm_events"]),
                ("API externa habilitada", "sim" if m["external_api_enabled"] else "não"),
                ("orçamento externo (micro-USD)", m["external_budget_micro_usd"]),
                ("eventos auditados", m["audit_events"]),
                ("cadeia de auditoria", "íntegra" if m["audit_chain_ok"] else "VIOLADA"),
            ]
        )
        + _table(["Evento", "Quantidade"], sorted(m["audit_events_by_type"].items()))
        + f"<p>{_e(m['note'])}</p>"
    )


def render(snap: Snapshot) -> str:
    body: list[Any] = [
        "<h1>BioGen AI — SuperCana</h1>",
        f"<p>Instantâneo <code>{_e(snap.snapshot_id)}</code>, gerado em {_e(snap.built_at)}. "
        "Dados públicos de metadados (ENA, OpenAlex); nada aqui é resultado experimental "
        "próprio.</p>",
        _search(snap),
        _graph(snap),
        _evidence(snap),
        _gaps(snap),
        _costs(snap),
    ]
    return (
        "<!DOCTYPE html>\n"
        '<html lang="pt-BR"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{csp()}">'
        '<meta name="referrer" content="no-referrer">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>BioGen AI — SuperCana</title>"
        f"<style>{STYLE}</style></head><body>" + "".join(body) + "</body></html>\n"
    )
