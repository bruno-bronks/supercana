"""Instantâneo sintético para os testes da API, do dashboard e da exportação (Sprint 7).

Dados inventados para teste; não são evidência.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from biogen.api import Request, Response, handle, load_openapi
from biogen.kg_build import build_graph
from biogen.snapshot import Snapshot, assemble

TOKEN = "t" * 40
BUILT_AT = "2026-12-16T00:00:00Z"
OPENAPI = load_openapi()


def cultivar(*, genotype: bool = True, expression: bool = False, assemblies: int = 0,
             runs: dict[str, int] | None = None, lit: int = 0) -> dict[str, Any]:  # fmt: skip
    return {
        "variants": ["X"],
        "species": ["Saccharum hybrid cultivar"],
        "samples": 2,
        "studies": ["PRJEB1"],
        "assemblies": [f"GCA_{i:09d}" for i in range(assemblies)],
        "runs": runs or {},
        "genotype": genotype,
        "expression": expression,
        "literature": [{"publication": "pub:doi:10.1/a"}] * lit,
        "observations": [],
        "comparable": [],
    }


def report(extra: Mapping[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    cultivars = {
        "SP803280": cultivar(expression=True, assemblies=2,
                             runs={"WGS (GENOMIC)": 3, "RNA-Seq (TRANSCRIPTOMIC)": 5}),
        "R570": cultivar(assemblies=1, runs={"WGS (GENOMIC)": 1}),
        "RB867515": cultivar(runs={"WGS (GENOMIC)": 1}),
        "Q240": cultivar(genotype=False, runs={"AMPLICON (GENOMIC)": 4}),
        **(extra or {}),
    }  # fmt: skip
    return {
        "cultivars": cultivars,
        "summary": {"named_cultivars": len(cultivars), "with_genotype": 3},
        "gaps": {
            "genotype_without_phenotype": sorted(k for k, c in cultivars.items() if c["genotype"]),
            "traits_without_observations": ["trait:biomass"],
            "records_without_cultivar": {"sample": 7},
        },
        "caveats": ["Mesmo nome de cultivar não garante o mesmo material genético."],
    }


def row(oa: str, title: str, *, doi: str | None = None, pmid: str | None = None,
        year: int = 2020) -> dict[str, Any]:  # fmt: skip
    return {
        "openalex_id": oa,
        "doi": doi,
        "pmid": pmid,
        "title": title,
        "year": year,
        "venue": "Revista",
        "work_type": "article",
        "content_license": "cc-by",
        "license_status": "open",
        "is_oa": 1,
        "metadata_license": "CC0-1.0",
        "source": "openalex",
        "source_url": f"https://openalex.org/{oa}",
        "raw_sha256": "a" * 64,
    }


ROWS = [
    row("W1", "Energy cane biomass yield in Brazil", doi="10.1/a"),
    row("W2", "Sugarcane fiber and lignin content", pmid="123"),
    row("W3", "Sucrose accumulation in sugarcane culms"),
]

HYPOTHESIS = {
    "id": "H-001",
    "statement": "Teste <b>sintético</b> & enunciado",
    "class": "documentado",
    "evidence": ["pub:doi:10.1/a"],
    "uncertainty": ["só título"],
    "refutation": "r",
    "status": "proposed",
    "reviewer": "none",
    "notes": "",
}

METRICS = {
    "audit_events": 2,
    "audit_events_by_type": {"ingest.run.completed": 1, "ingest.run.started": 1},
    "audit_chain_ok": True,
    "audit_first_invalid_line": None,
    "paid_llm_events": 0,
    "external_api_enabled": False,
    "external_budget_micro_usd": 0,
    "note": "nota",
}


def snapshot(*, rows: Sequence[dict[str, Any]] = ROWS, rep: dict[str, Any] | None = None,
             hyps: tuple[Mapping[str, Any], ...] = (HYPOTHESIS,),
             graph: bool = True) -> Snapshot:  # fmt: skip
    return assemble(
        report=rep or report(),
        catalog_rows=list(rows),
        graph=build_graph(rows) if graph else None,
        hyps=(hyps, "válido", "h" * 64),
        observations=[],
        metrics=METRICS,
        built_at=BUILT_AT,
        samples=20,
    )


SNAP = snapshot()


def call(target: str, *, method: str = "GET", token: str | None = TOKEN,
         headers: Mapping[str, str] | None = None, body: int = 0,
         snap: Snapshot = SNAP) -> Response:  # fmt: skip
    h = dict(headers or {})
    if token is not None:
        h.setdefault("authorization", f"Bearer {token}")
    return handle(snap, TOKEN, Request(method, target, h, body), OPENAPI)


def header(resp: Response, name: str) -> str | None:
    found = [v for k, v in resp.headers if k.lower() == name.lower()]
    return found[0] if found else None
