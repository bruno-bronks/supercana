"""INV-54: a saída do verificador nunca repete conteúdo do arquivo. INV-55: válido ⇒ completo."""

import json

from hypothesis import given
from hypothesis import strategies as st

from biogen import partner
from tests.unit.test_partner import ROW, csv_of

SECRET = "ZZSEGREDO9"  # marcador sintético


@given(st.sampled_from([c for c in partner.COLUMNS if c != "trait"]), st.booleans())
def test_output_never_echoes_cells(column: str, second: bool) -> None:
    rows = [{**ROW, column: SECRET}]
    if second:
        rows.append(ROW)
    assert SECRET not in json.dumps(partner.check(csv_of(*rows)))


@given(st.sampled_from(partner.REQUIRED))
def test_missing_required_cell_is_never_valid(column: str) -> None:
    out = partner.check(csv_of({**ROW, column: ""}))
    assert out["status"] == "invalid"


@given(st.binary(max_size=400))
def test_arbitrary_bytes_never_crash(data: bytes) -> None:
    try:
        out = partner.check(data)
    except partner.PartnerError:
        return
    assert out["status"] in {"valid", "invalid"}
