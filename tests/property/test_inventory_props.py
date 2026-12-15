"""Propriedades: INV-29 (registro ENA é dado), INV-30 (cultivar conservadora), INV-32."""

import json
import re

from hypothesis import given, settings
from hypothesis import strategies as st

from biogen.cultivar import CultivarClass, classify, cultivar_key, find_codes, is_code, resolve
from biogen.ingest.ena import FIELDS, EnaParseError, parse_records

code_like = st.from_regex(r"[A-Z]{1,4}[ -]?[0-9]{2,3}[ -]?[0-9]{1,4}", fullmatch=True)
any_text = st.text(max_size=80)


@given(any_text)
@settings(max_examples=300)
def test_classify_never_fails_and_named_keys_are_canonical(text: str) -> None:
    cls, key = classify(text)
    if cls is CultivarClass.NAMED:
        assert key is not None
        assert re.fullmatch(r"[A-Z0-9]+", key)
        assert not key.isdigit()
    else:
        assert key is None


@given(code_like)
def test_key_ignores_case_and_punctuation(code: str) -> None:
    variants = {code, code.lower(), code.replace(" ", "-"), code.replace("-", ""), f" {code}. "}
    assert {classify(v) for v in variants} == {classify(code)}
    assert classify(code)[1] == cultivar_key(code)


@given(code_like, code_like)
def test_two_codes_are_never_one_cultivar(a: str, b: str) -> None:
    assert classify(f"{a} x {b}")[0] is CultivarClass.COMPOSITE
    if is_code(cultivar_key(a.split(maxsplit=1)[0])) and is_code(
        cultivar_key(b.split(maxsplit=1)[0])
    ):
        assert (
            classify(f"{a.split(maxsplit=1)[0]} {b.split(maxsplit=1)[0]}")[0]
            is CultivarClass.COMPOSITE
        )


@given(st.sampled_from(["missing", "not collected", "Hbrido", "unknown 12", "restricted access"]))
def test_missing_markers_never_become_named(marker: str) -> None:
    assert resolve(marker, marker, "Saccharum officinarum").key is None


@given(st.lists(code_like, max_size=5), any_text)
def test_found_codes_are_known_codes(codes: list[str], noise: str) -> None:
    keys = {cultivar_key(c) for c in codes}
    found = find_codes(f"{noise} {' '.join(codes)}", keys)
    assert found <= keys
    assert all(is_code(k) for k in found)


@given(st.binary(max_size=200))
def test_arbitrary_bytes_never_crash_parser(raw: bytes) -> None:
    try:
        ok, bad = parse_records("sample", raw)
    except EnaParseError:
        return
    assert all(r.kind == "sample" for r in ok)
    assert len(bad) >= 0


row_values = st.one_of(st.none(), st.text(max_size=30), st.integers(), st.booleans())


@given(st.lists(st.dictionaries(st.sampled_from(FIELDS["sample"]), row_values), max_size=20))
@settings(max_examples=150)
def test_every_row_is_accepted_or_quarantined(rows: list[dict[str, object]]) -> None:
    ok, bad = parse_records("sample", json.dumps(rows).encode())
    assert len(ok) + len(bad) == len(rows)
    for r in ok:
        assert re.fullmatch(r"SAM[EDN][A-Z]?\d+|[EDS]RS\d+", r.accession)
        assert set(r.fields) <= set(FIELDS["sample"])
