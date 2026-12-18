"""INV-48/49 por propriedade: alteração ou corte nunca passa com chave e âncora."""

import json
import tempfile
from pathlib import Path

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from biogen.audit import AuditKey, AuditLog, check, make_anchor
from biogen.jsonl import lines as jsonl_lines

pytestmark = pytest.mark.property

KEY = AuditKey(key=b"\x07" * 32, first_seq=0)
values = st.one_of(st.integers(), st.text(max_size=8), st.booleans(), st.none())


EVENTS = st.lists(
    st.dictionaries(st.text(min_size=1, max_size=5), values, max_size=3), min_size=1, max_size=8
)


@settings(deadline=None)  # arquivos temporários no Windows têm latência variável
@given(data=EVENTS, pick=st.integers(min_value=0), new=values)
def test_any_field_change_is_detected(
    data: list[dict[str, object]], pick: int, new: object
) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "a.jsonl"
        with AuditLog(path, clock=lambda: "T", key=KEY) as log:
            for d in data:
                log.append("r", "e", d)
        lines = jsonl_lines(path.read_text(encoding="utf-8"))
        i = pick % len(lines)
        rec = json.loads(lines[i])
        changed = {**rec, "data": {**rec["data"], "__x": new}}
        assume(changed != rec)
        lines[i] = json.dumps(changed, ensure_ascii=False, sort_keys=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        v = check(path, KEY)
        assert not v.ok
        assert v.first_invalid == i


@settings(deadline=None)
@given(n=st.integers(min_value=1, max_value=10), cut=st.integers(min_value=1))
def test_tail_cut_is_detected_by_anchor(n: int, cut: int) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "a.jsonl"
        with AuditLog(path, clock=lambda: "T", key=KEY) as log:
            for i in range(n):
                log.append("r", "e", {"i": i})
        anchor = make_anchor(path, KEY, created_at="T")
        lines = jsonl_lines(path.read_text(encoding="utf-8"))
        keep = n - 1 - (cut % n)
        path.write_text("".join(x + "\n" for x in lines[:keep]), encoding="utf-8", newline="\n")
        v = check(path, KEY, anchor)
        assert (v.ok, v.reason) == (False, "trilha mais curta que a âncora")
