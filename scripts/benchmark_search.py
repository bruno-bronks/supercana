"""Benchmark comparativo da Sprint 3: lexical × vector × hybrid × graphrag.

Uso: uv run python scripts/benchmark_search.py [--queries benchmarks/sprint3/queries.json]
Grava reports/benchmark-sprint3.json. Exit 2 se o corpus não confere com o SHA registrado.
Os julgamentos são provisórios (ver o campo `status` do arquivo de consultas).
"""

import argparse
import hashlib
import json
import platform
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from biogen import __version__
from biogen.evaluation import (
    mean,
    ndcg_at_k,
    percentile,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from biogen.graphrag import MIN_COVERAGE, Options, answer
from biogen.kg_build import LEXICON_VERSION, build_graph
from biogen.search import HybridSearcher, coverage, docs_from_rows, tokens

ROOT = Path(__file__).resolve().parents[1]
K = 10
REPEATS = 3  # latência = mediana de 3 execuções por consulta


def _run_modes(
    searcher: HybridSearcher, graph: Any
) -> dict[str, Callable[[str], tuple[list[str], bool]]]:
    """Cada modo devolve (openalex_ids ranqueados, absteve?)."""

    def retrieval(mode: str) -> Callable[[str], tuple[list[str], bool]]:
        def run(q: str) -> tuple[list[str], bool]:
            hits = searcher.search(q, K, mode)
            titles = [searcher.docs[h.doc_id].title for h in hits]
            q_tok = tokens(q)
            abstain = max((coverage(q_tok, t) for t in titles), default=0.0) < MIN_COVERAGE
            return [searcher.docs[h.doc_id].openalex_id for h in hits], abstain

        return run

    def graphrag(depth: int) -> Callable[[str], tuple[list[str], bool]]:
        def run(q: str) -> tuple[list[str], bool]:
            r = answer(q, graph, searcher, Options(k=K, depth=depth))
            return [x["openalex_id"] for x in r["results"]], r["status"] == "abstained"

        return run

    return {
        "lexical": retrieval("lexical"),
        "vector": retrieval("vector"),
        "hybrid": retrieval("hybrid"),
        "graphrag_d0": graphrag(0),
        "graphrag_d1": graphrag(1),
        "graphrag_d2": graphrag(2),
    }


def _time(fn: Callable[[str], tuple[list[str], bool]], q: str) -> tuple[list[str], bool, float]:
    samples = []
    out: tuple[list[str], bool] = ([], True)
    for _ in range(REPEATS):
        t0 = time.perf_counter()
        out = fn(q)
        samples.append((time.perf_counter() - t0) * 1000)
    return out[0], out[1], sorted(samples)[REPEATS // 2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", default=str(ROOT / "benchmarks/sprint3/queries.json"))
    ap.add_argument("--out", default=str(ROOT / "reports/benchmark-sprint3.json"))
    args = ap.parse_args(argv)
    spec = json.loads(Path(args.queries).read_text(encoding="utf-8"))
    corpus_path = ROOT / spec["corpus"]["file"]
    raw = corpus_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != spec["corpus"]["sha256"]:
        print(json.dumps({"status": "error", "error": "corpus não confere com o SHA-256"}))
        return 2
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    searcher = HybridSearcher(docs_from_rows(rows))
    graph = build_graph(rows)
    modes = _run_modes(searcher, graph)

    report: dict[str, Any] = {
        "status": "completed",
        "judgments": {
            "version": spec["version"],
            "status": spec["status"],
            "labeled_by": spec["labeled_by"],
        },
        "corpus": {"publications": len(rows), "sha256": spec["corpus"]["sha256"]},
        "k": K,
        "code_version": __version__,
        "lexicon_version": LEXICON_VERSION,
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
        "modes": {},
    }
    for name, fn in modes.items():
        per_query = []
        latencies = []
        for q in spec["queries"]:
            ranked, abstained, ms = _time(fn, q["text"])
            latencies.append(ms)
            rel = set(q["relevant"])
            oos = bool(q.get("out_of_scope"))
            got = [] if abstained else ranked
            row: dict[str, Any] = {
                "id": q["id"],
                "abstained": abstained,
                "correct_abstention": abstained == oos,
                "latency_ms": round(ms, 3),
            }
            if not oos:
                row |= {
                    "p@5": precision_at_k(got, rel, 5),
                    "r@10": recall_at_k(got, rel, K),
                    "ndcg@10": ndcg_at_k(got, rel, K),
                    "rr": reciprocal_rank(got, rel, K),
                    "top3": got[:3],
                }
            per_query.append(row)
        ins = [r for r in per_query if "p@5" in r]
        oos_rows = [r for r in per_query if "p@5" not in r]
        report["modes"][name] = {
            "summary": {
                "p@5": round(mean([r["p@5"] for r in ins]), 4),
                "r@10": round(mean([r["r@10"] for r in ins]), 4),
                "ndcg@10": round(mean([r["ndcg@10"] for r in ins]), 4),
                "mrr": round(mean([r["rr"] for r in ins]), 4),
                "in_scope_answered": sum(not r["abstained"] for r in ins),
                "in_scope_total": len(ins),
                "out_of_scope_abstained": sum(r["abstained"] for r in oos_rows),
                "out_of_scope_total": len(oos_rows),
                "latency_ms_p50": round(percentile(latencies, 50), 3),
                "latency_ms_p95": round(percentile(latencies, 95), 3),
            },
            "per_query": per_query,
        }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {m: v["summary"] for m, v in report["modes"].items()}
    print(json.dumps({"status": "completed", "out": str(out), "summary": summary}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
