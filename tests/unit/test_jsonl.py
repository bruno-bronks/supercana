"""Leitor de linhas JSONL (regressão da Sprint 8: separadores Unicode dentro de strings)."""

import json
from pathlib import Path

import pytest

from biogen.audit import AuditLog, check
from biogen.hypotheses import parse
from biogen.jsonl import lines
from tests.snapshot_fixture import HYPOTHESIS

SEPARATORS = ["\x85", "\u2028", "\u2029", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e"]


def test_lines_split_only_on_lf() -> None:
    assert lines("") == []
    assert lines("a") == ["a"]
    assert lines("a\n") == ["a"]
    assert lines("a\r\nb\r\n") == ["a", "b"]
    assert lines("a\n\nb") == ["a", "", "b"]
    assert lines("x\u2028y\x85z\n") == ["x\u2028y\x85z"]
    assert lines("a\r") == ["a"]


@pytest.mark.parametrize("sep", SEPARATORS)
def test_audit_event_with_unicode_separator_round_trips(tmp_path: Path, sep: str) -> None:
    path = tmp_path / "a.jsonl"
    with AuditLog(path, clock=lambda: "T") as log:
        log.append("r", "e", {"t": f"antes{sep}depois"})
    with AuditLog(path, clock=lambda: "T") as log:  # reabrir lê a última linha certa
        log.append("r", "e", {"t": "segundo"})
    assert AuditLog.verify(path) == (True, None)
    assert check(path).events == 2


@pytest.mark.parametrize("sep", SEPARATORS)
def test_hypothesis_statement_with_unicode_separator(sep: str) -> None:
    text = json.dumps({**HYPOTHESIS, "statement": f"a{sep}b"}, ensure_ascii=False) + "\n"
    assert [h.statement for h in parse(text)] == [f"a{sep}b"]
