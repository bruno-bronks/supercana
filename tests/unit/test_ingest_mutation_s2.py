"""Sprint 2 — lacunas reais apontadas por mutantes em raw_store, identifiers, openalex e catalog."""

import json
import os
from pathlib import Path

import pytest

from biogen.catalog import Catalog
from biogen.ingest.identifiers import normalize_doi
from biogen.ingest.openalex import ParseError, QuarantinedRecord, parse_works
from biogen.ingest.raw_store import RawStore, RawStoreError

URL = "https://api.openalex.org/works?search=x"


def test_manifest_line_exact_and_name(tmp_path: Path) -> None:
    store = RawStore(tmp_path, clock=lambda: "T0")
    sha = store.put(b"abc", source="openalex", url=URL)
    assert "manifest.jsonl" in os.listdir(tmp_path)  # nome exato (FS do Windows ignora caixa)
    line = (tmp_path / "manifest.jsonl").read_text(encoding="utf-8")
    assert (
        line
        == json.dumps(
            {"bytes": 3, "retrieved_at": "T0", "sha256": sha, "source": "openalex", "url": URL}
        )
        + "\n"
    )
    assert line.index('"bytes"') < line.index('"url"')  # chaves ordenadas


def test_default_clock_is_utc(tmp_path: Path) -> None:
    RawStore(tmp_path).put(b"x", source="openalex", url=URL)
    entry = json.loads((tmp_path / "manifest.jsonl").read_text(encoding="utf-8"))
    assert entry["retrieved_at"].endswith("+00:00")


def test_get_invalid_id_message(tmp_path: Path) -> None:
    with pytest.raises(RawStoreError, match=r"^identificador raw inválido$"):
        RawStore(tmp_path).get("../x")


def test_doi_with_letter_x_is_valid() -> None:
    assert normalize_doi("https://doi.org/10.1234/ABX.9") == "10.1234/abx.9"


def test_parse_error_message_for_missing_results() -> None:
    with pytest.raises(ParseError, match=r"^estrutura inesperada: falta lista 'results'$"):
        parse_works(b'{"x": 1}')


def test_quarantine_serializes_non_json_values_and_find_message(tmp_path: Path) -> None:
    with Catalog(tmp_path / "c.sqlite") as cat:
        run = cat.start_run("openalex", "q", raw_sha256="a" * 64)
        cat.quarantine(run, QuarantinedRecord("r", {"p": Path("a")}))
        assert cat.quarantined()[0]["payload"] == '{"p": "a"}'
        with pytest.raises(ValueError, match=r"^informe exatamente uma chave$"):
            cat.find()
