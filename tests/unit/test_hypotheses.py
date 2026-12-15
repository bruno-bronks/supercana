"""INV-37 a INV-39 — registro de hipóteses. Entradas sintéticas; não são evidência."""

import json
import re
from typing import Any

import pytest

from biogen.hypotheses import (
    MAX_TEXT,
    HypothesisError,
    as_dict,
    parse,
    summary,
    validate,
)

PUBS = {"pub:doi:10.1/a", "pub:doi:10.1/b"}
ACC = {("assembly", "GCA_000000001"), ("read_run", "SRR1")}


def entry(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "H-001",
        "statement": "s",
        "class": "hipótese",
        "evidence": ["ena:assembly:GCA_000000001"],
        "uncertainty": ["metadado≠genótipo"],
        "refutation": "r",
        "status": "proposed",
        "reviewer": "none",
        "notes": "",
    }
    return {**base, **kw}


def check(*objs: dict[str, Any]) -> list[Any]:
    text = "\n".join(json.dumps(o, ensure_ascii=False) for o in objs)
    return validate(parse(text), PUBS, ACC)


def test_valid_registry_roundtrip_and_summary() -> None:
    items = check(
        entry(),
        entry(id="H-002", **{"class": "documentado"}, evidence=["pub:doi:10.1/a"],
              uncertainty=["só título"]),
        entry(id="H-003", **{"class": "associação"}, evidence=["pub:doi:10.1/a", "pub:doi:10.1/b",
              "ena:read_run:SRR1"], uncertainty=["só título", "ambiente"], status="reviewed-ia",
              reviewer="ia"),
        entry(id="H-004", **{"class": "validação experimental"}, status="accepted",
              reviewer="humano"),
    )  # fmt: skip
    assert summary(items) == {
        "hypotheses": 4,
        "by_class": {"documentado": 1, "associação": 1, "hipótese": 1, "validação experimental": 1},
        "by_status": {"proposed": 2, "reviewed-ia": 1, "accepted": 1, "rejected": 0},
        "ids": ["H-001", "H-002", "H-003", "H-004"],
    }
    assert as_dict(items[0]) == entry()


@pytest.mark.parametrize(
    ("patch", "msg"),
    [
        ({"id": "H-1"}, "id inválido"),
        ({"class": "fato"}, "classe desconhecida: fato"),
        ({"status": "done"}, "status desconhecido: done"),
        ({"reviewer": "bot"}, "revisor desconhecido: bot"),
        ({"uncertainty": ["achismo", "ambiente", "zzz"]}, "incerteza fora do vocabulário: achismo, zzz"),  # noqa: E501
        ({"evidence": ["pub:doi:10.1/nao"]}, "evidência inexistente: pub:doi:10.1/nao"),
        ({"evidence": ["ena:assembly:GCA_999"]}, "evidência inexistente: ena:assembly:GCA_999"),
        ({"evidence": ["ena:sample:GCA_000000001"]}, "evidência inexistente: ena:sample:GCA_000000001"),  # noqa: E501
        ({"evidence": ["https://x"]}, "evidência inexistente: https://x"),
        ({"class": "associação", "evidence": ["pub:doi:10.1/a"], "uncertainty": ["só título"]},
         "associação exige 2 publicações distintas"),
        ({"class": "documentado", "evidence": ["pub:doi:10.1/a"]},
         "evidência de catálogo é só título: declarar 'só título'"),
        ({"class": "validação experimental"}, "validação experimental exige aceite humano"),
        ({"class": "validação experimental", "status": "accepted", "reviewer": "ia"},
         "validação experimental exige aceite humano"),
        ({"status": "accepted", "reviewer": "ia"}, "aceite exige revisor humano"),
        ({"status": "proposed", "reviewer": "ia"}, "proposta não tem revisor"),
        ({"status": "reviewed-ia", "reviewer": "humano"}, "reviewed-ia exige revisor ia"),
    ],
)  # fmt: skip
def test_rule_violations_are_named(patch: dict[str, Any], msg: str) -> None:
    with pytest.raises(HypothesisError, match=f"^H-{'1' if patch.get('id') else '001'}"):
        check(entry(**patch))
    with pytest.raises(HypothesisError) as err:
        check(entry(**patch))
    assert str(err.value) == f"{entry(**patch)['id']}: {msg}"


def test_rejected_by_human_is_allowed() -> None:
    assert check(entry(status="rejected", reviewer="humano"))[0].status == "rejected"


def test_duplicate_id_rejects_registry() -> None:
    with pytest.raises(HypothesisError, match=r"^H-001: id repetido$"):
        check(entry(), entry())


@pytest.mark.parametrize(
    ("line", "msg"),
    [
        ("{", "linha 1: JSON inválido"),
        ("[1]", "linha 1: registro não é objeto"),
        (json.dumps({"id": "H-001"}), "linha 1: campos ausentes: class, evidence, notes, "
         "refutation, reviewer, statement, status, uncertainty"),
        (json.dumps(entry(a=1, b=2)), "linha 1: campos desconhecidos: a, b"),
        (json.dumps(entry(statement=" ")), "linha 1: campo vazio: statement"),
        (json.dumps(entry(refutation=7)), "linha 1: campo não textual: refutation"),
        (json.dumps(entry(notes="n" * (MAX_TEXT + 1))), "linha 1: campo excede tamanho: notes"),
        (json.dumps(entry(evidence=[])), "linha 1: lista vazia ou inválida: evidence"),
        (json.dumps(entry(evidence="pub")), "linha 1: lista vazia ou inválida: evidence"),
        (json.dumps(entry(uncertainty=[1])), "linha 1: item não textual: uncertainty"),
        (json.dumps(entry(uncertainty=["ambiente", "ambiente"])), "linha 1: item repetido: uncertainty"),  # noqa: E501
    ],
)  # fmt: skip
def test_parse_errors_are_exact(line: str, msg: str) -> None:
    with pytest.raises(HypothesisError, match=f"^{re.escape(msg)}$"):
        parse(line)


def test_parse_skips_blank_lines_and_counts_lines() -> None:
    good = json.dumps(entry())
    assert len(parse(f"\n{good}\n\n")) == 1
    with pytest.raises(HypothesisError, match=r"^linha 3: JSON inválido$"):
        parse(f"{good}\n\n{{")


def test_text_limit_is_inclusive_and_stripped() -> None:
    [h] = parse(json.dumps(entry(notes="n" * MAX_TEXT, statement="  s  ")))
    assert (len(h.notes), h.statement) == (MAX_TEXT, "s")


@pytest.mark.parametrize(
    ("patch", "msg"),
    [
        ({"reviewer": "humano ", "status": "accepted"}, "revisor desconhecido: humano "),
        ({"status": "Accepted", "reviewer": "humano"}, "status desconhecido: Accepted"),
        ({"class": " hipótese"}, "classe desconhecida:  hipótese"),
        ({"id": "H-001 "}, "id inválido"),
    ],
)
def test_enumerated_fields_are_exact(patch: dict[str, Any], msg: str) -> None:
    with pytest.raises(HypothesisError) as err:
        check(entry(**patch))
    assert str(err.value) == f"{entry(**patch)['id']}: {msg}"


@pytest.mark.parametrize("field", ["id", "class", "status", "reviewer"])
def test_enumerated_field_must_be_text(field: str) -> None:
    with pytest.raises(HypothesisError, match=rf"^linha 1: campo não textual: {field}$"):
        parse(json.dumps(entry(**{field: 1})))


def test_association_with_catalog_titles_must_declare_title_only() -> None:
    pubs = ["pub:doi:10.1/a", "pub:doi:10.1/b"]
    with pytest.raises(HypothesisError) as err:
        check(entry(**{"class": "associação"}, evidence=pubs, uncertainty=["ambiente"]))
    assert str(err.value) == ("H-001: evidência de catálogo é só título: declarar 'só título'")


def test_documented_fact_may_rest_on_ena_metadata_without_title_flag() -> None:
    [h] = check(entry(**{"class": "documentado"}, uncertainty=["metadado≠genótipo"]))
    assert h.cls == "documentado"
    mixed = entry(**{"class": "documentado"}, evidence=["ena:read_run:SRR1", "pub:doi:10.1/a"])
    with pytest.raises(HypothesisError, match="declarar 'só título'"):
        check(mixed)


def test_conflicting_species_is_in_vocabulary() -> None:
    assert check(entry(uncertainty=["espécie conflitante"]))[0].uncertainty == (
        "espécie conflitante",
    )
