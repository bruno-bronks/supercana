"""RNF: documentação sincronizada — links do INDEX e matriz de rastreabilidade válidos."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_index_links_resolve() -> None:
    index = ROOT / "docs" / "INDEX.md"
    for target in re.findall(r"\]\(([^)#]+)\)", index.read_text(encoding="utf-8")):
        assert (index.parent / target).exists(), target


def test_every_invariant_has_existing_test() -> None:
    matrix = (ROOT / "docs" / "specs" / "traceability.md").read_text(encoding="utf-8")
    rows = [r for r in matrix.splitlines() if r.startswith("| INV-")]
    assert len(rows) >= 10
    for row in rows:
        tests = re.findall(r"`(tests/[^`:]+)(?:::([^`]+))?`", row)
        assert tests, row
        for path, name in tests:
            text = (ROOT / path).read_text(encoding="utf-8")
            if name:
                assert f"def {name}" in text, (path, name)
