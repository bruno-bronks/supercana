"""Validação do Graphify contra o oráculo `ast` (Sprint 2): métricas sobre fixture sintética."""

import json
import os
from pathlib import Path

import pytest

from biogen.integrations.graphify_validate import (
    Score,
    _line,
    compare,
    graphify_facts,
    oracle_facts,
    validate,
)

SRC = """import os
from json import dumps

class A:
    def m(self):
        pass

async def f():
    class Inner:
        pass
"""


def write(tmp_path: Path) -> Path:
    (tmp_path / "pkg" / "__pycache__").mkdir(parents=True)
    (tmp_path / "pkg" / "__pycache__" / "x.py").write_text("import sys\n", encoding="utf-8")
    p = tmp_path / "pkg" / "mod.py"
    p.write_text(SRC, encoding="utf-8")
    return p


def test_oracle_facts(tmp_path: Path) -> None:
    p = write(tmp_path)
    o = oracle_facts(tmp_path, [p])
    assert o == {
        "imports": {("pkg/mod.py", 1), ("pkg/mod.py", 2)},
        "classes": {("pkg/mod.py", 4), ("pkg/mod.py", 9)},
        "functions": {("pkg/mod.py", 5), ("pkg/mod.py", 8)},
    }


GRAPH = {
    "nodes": [
        {
            "source_file": "pkg/mod.py",
            "source_location": "L4",
            "_origin": "ast",
            "_callable": True,
            "_callable_class": True,
        },
        {"source_file": "pkg/mod.py", "source_location": "L5", "_origin": "ast", "_callable": True},
        {"source_file": "pkg/mod.py", "source_location": "L8", "_origin": "ast", "_callable": True},
        {"source_file": "pkg/mod.py", "source_location": "L1", "_origin": "ast"},  # módulo
        {"source_file": "pkg/mod.py", "source_location": "L6", "_origin": "llm", "_callable": True},
        {"source_file": "outro.py", "source_location": "L1", "_origin": "ast", "_callable": True},
        {"source_file": "pkg/mod.py", "source_location": "?", "_origin": "ast", "_callable": True},
    ],
    "links": [
        {"relation": "imports", "source_file": "pkg/mod.py", "source_location": "L1"},
        {"relation": "imports_from", "source_file": "pkg/mod.py", "source_location": "L2"},
        {"relation": "calls", "source_file": "pkg/mod.py", "source_location": "L6"},
        {"relation": "imports", "source_file": "outro.py", "source_location": "L3"},
        {"relation": "imports", "source_file": "pkg/mod.py", "source_location": None},
    ],
    "built_at_commit": "abc",
}


def test_graphify_facts_filters_by_relation_origin_file_and_location() -> None:
    g = graphify_facts(GRAPH, {"pkg/mod.py"})
    assert g == {
        "imports": {("pkg/mod.py", 1), ("pkg/mod.py", 2)},
        "classes": {("pkg/mod.py", 4)},
        "functions": {("pkg/mod.py", 5), ("pkg/mod.py", 8)},
    }
    assert graphify_facts({"edges": GRAPH["links"]}, {"pkg/mod.py"})["imports"] == {
        ("pkg/mod.py", 1),
        ("pkg/mod.py", 2),
    }


def test_scores() -> None:
    s = Score(oracle=4, graphify=2, matched=2)
    assert (s.precision, s.recall) == (1.0, 0.5)
    assert (Score(0, 0, 0).precision, Score(0, 0, 0).recall) == (1.0, 1.0)
    o = {"imports": {("a", 1)}, "classes": {("a", 2), ("a", 3)}, "functions": set()}
    t = {"imports": {("a", 1), ("a", 9)}, "classes": {("a", 2)}, "functions": set()}
    assert compare(o, t) == {
        "imports": Score(1, 2, 1),
        "classes": Score(2, 1, 1),
        "functions": Score(0, 0, 0),
    }


def test_validate_end_to_end(tmp_path: Path) -> None:
    write(tmp_path)
    gj = tmp_path / "graph.json"
    gj.write_text(json.dumps(GRAPH), encoding="utf-8")
    r = validate(tmp_path, gj, ["pkg"])
    assert r["files"] == 1  # __pycache__ ignorado
    assert (r["stale"], r["stale_files"]) == (False, [])
    assert r["built_at_commit"] == "abc"
    assert r["scores"]["classes"] == {
        "oracle": 2,
        "graphify": 1,
        "matched": 1,
        "precision": 1.0,
        "recall": 0.5,
    }
    assert r["missed_sample"]["classes"] == [("pkg/mod.py", 9)]  # classe aninhada
    assert r["spurious_sample"] == {"imports": [], "classes": [], "functions": []}


@pytest.mark.parametrize(
    ("loc", "expected"), [("L12", 12), ("12", None), ("Lx", None), (None, None)]
)
def test_line_parsing(loc: object, expected: int | None) -> None:
    assert _line(loc) == expected


def test_stale_graph_is_flagged(tmp_path: Path) -> None:
    p = write(tmp_path)
    gj = tmp_path / "graph.json"
    gj.write_text(json.dumps(GRAPH), encoding="utf-8")
    later = gj.stat().st_mtime + 10
    os.utime(p, (later, later))
    r = validate(tmp_path, gj, ["pkg"])
    assert (r["stale"], r["stale_files"]) == (True, ["pkg/mod.py"])
