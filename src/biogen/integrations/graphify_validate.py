"""Validação do grafo de código do Graphify contra um oráculo independente (`ast` da stdlib).

Compara pares (arquivo, linha) por categoria:
- imports: `import`/`from … import` × arestas `imports`/`imports_from`;
- classes: `class` × nós com `_callable_class`;
- functions: `def`/`async def` (inclui métodos) × nós `_callable` que não são classe.
Mede precisão e recall reais. Não chama a ferramenta: lê o `graph.json` já gerado.
"""

import ast
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

Fact = tuple[str, int]
CATEGORIES = ("imports", "classes", "functions")


@dataclass(frozen=True, slots=True)
class Score:
    oracle: int
    graphify: int
    matched: int

    @property
    def precision(self) -> float:
        return self.matched / self.graphify if self.graphify else 1.0

    @property
    def recall(self) -> float:
        return self.matched / self.oracle if self.oracle else 1.0


def _line(loc: object) -> int | None:
    if isinstance(loc, str) and loc.startswith("L") and loc[1:].isdigit():
        return int(loc[1:])
    return None


def oracle_facts(root: Path, files: Iterable[Path]) -> dict[str, set[Fact]]:
    out: dict[str, set[Fact]] = {c: set() for c in CATEGORIES}
    for f in files:
        rel = f.relative_to(root).as_posix()
        tree = ast.parse(f.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import | ast.ImportFrom):
                out["imports"].add((rel, node.lineno))
            elif isinstance(node, ast.ClassDef):
                out["classes"].add((rel, node.lineno))
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                out["functions"].add((rel, node.lineno))
    return out


def graphify_facts(graph: dict[str, Any], files: set[str]) -> dict[str, set[Fact]]:
    out: dict[str, set[Fact]] = {c: set() for c in CATEGORIES}
    for link in graph.get("links", graph.get("edges", [])):
        line = _line(link.get("source_location"))
        if link.get("relation") in {"imports", "imports_from"} and line is not None:
            src = str(link.get("source_file", ""))
            if src in files:
                out["imports"].add((src, line))
    for node in graph.get("nodes", []):
        src, line = str(node.get("source_file", "")), _line(node.get("source_location"))
        if src not in files or line is None or node.get("_origin") != "ast":
            continue
        if node.get("_callable_class"):
            out["classes"].add((src, line))
        elif node.get("_callable"):
            out["functions"].add((src, line))
    return out


def compare(oracle: dict[str, set[Fact]], tool: dict[str, set[Fact]]) -> dict[str, Score]:
    return {c: Score(len(oracle[c]), len(tool[c]), len(oracle[c] & tool[c])) for c in CATEGORIES}


def validate(root: Path, graph_json: Path, dirs: Iterable[str]) -> dict[str, Any]:
    files = sorted(
        p for d in dirs for p in (root / d).rglob("*.py") if "__pycache__" not in p.parts
    )
    rels = {p.relative_to(root).as_posix() for p in files}
    graph = json.loads(graph_json.read_text(encoding="utf-8"))
    oracle = oracle_facts(root, files)
    tool = graphify_facts(graph, rels)
    scores = compare(oracle, tool)
    built = graph_json.stat().st_mtime
    stale = sorted(p.relative_to(root).as_posix() for p in files if p.stat().st_mtime > built)
    return {
        "files": len(files),
        "stale": bool(stale),  # grafo mais velho que o código: métricas não valem
        "stale_files": stale[:10],
        "built_at_commit": graph.get("built_at_commit"),
        "scores": {
            c: {
                "oracle": s.oracle,
                "graphify": s.graphify,
                "matched": s.matched,
                "precision": round(s.precision, 4),
                "recall": round(s.recall, 4),
            }
            for c, s in scores.items()
        },
        "missed_sample": {c: sorted(oracle[c] - tool[c])[:5] for c in CATEGORIES},
        "spurious_sample": {c: sorted(tool[c] - oracle[c])[:5] for c in CATEGORIES},
    }
