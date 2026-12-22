"""Conversão JATS → texto normalizado (Sprint 10; INV-58, T40)."""

import pytest

from biogen import jats

DOCTYPE = (
    '<!DOCTYPE article PUBLIC "-//NLM//DTD JATS (Z39.96) Journal Archiving and Interchange '
    'DTD with MathML3 v1.4 20241031//EN" "JATS-archivearticle1-4-mathml3.dtd">'
)


def doc(body: str, *, doctype: str = DOCTYPE) -> bytes:
    return f'<?xml version="1.0" encoding="UTF-8"?>{doctype}<article>{body}</article>'.encode()


ARTICLE = doc(
    "<front><article-meta><title-group><article-title>Dry  matter of\n cultivars"
    "</article-title></title-group></article-meta></front>"
    "<body><sec><title>Results</title>"
    "<p>Yield was <italic>high</italic> in RB867515 (Table 1).</p>"
    "<table-wrap><label>Table 1</label><caption><p>Dry matter yield (t ha<sup>−1</sup>)</p>"
    "</caption><table><thead><tr><th>Cultivar</th><th>DMY</th></tr></thead>"
    "<tbody><tr><td>RB867515</td><td>45.3</td></tr><tr><td>SP80-3280</td><td>38,1</td></tr>"
    "</tbody></table></table-wrap></sec></body>"
)


def test_renders_blocks_and_table_rows_in_document_order() -> None:
    assert jats.to_text(ARTICLE).split("\n") == [
        "Dry matter of cultivars",
        "Results",
        "Yield was high in RB867515 (Table 1).",
        "Table 1",
        "Dry matter yield (t ha−1)",
        "Cultivar | DMY",
        "RB867515 | 45.3",
        "SP80-3280 | 38,1",
    ]


def test_table_inside_paragraph_is_not_merged_into_the_paragraph() -> None:
    body = (
        "<p>Before <table-wrap><table><tr><td>A1</td><td>2</td></tr></table></table-wrap>after.</p>"
    )
    assert jats.to_text(doc(body)).split("\n") == ["Before after.", "A1 | 2"]


def test_empty_blocks_are_dropped_and_output_is_deterministic() -> None:
    data = doc("<p> </p><p>x</p><sec><title/></sec>")
    assert jats.to_text(data) == "x"
    assert jats.to_text(ARTICLE) == jats.to_text(ARTICLE)


def test_doctype_with_external_dtd_is_accepted_without_fetching() -> None:
    assert jats.to_text(doc("<p>ok</p>")) == "ok"
    assert jats.to_text(doc("<p>ok</p>", doctype="")) == "ok"


@pytest.mark.parametrize(
    "data",
    [
        doc("<p>&x;</p>", doctype='<!DOCTYPE article [<!ENTITY x "boom">]>'),
        doc("<p>a</p>", doctype="<!DOCTYPE article [<!element p ANY>]>"),
        b'<?xml version="1.0"?><!doctype article SYSTEM "x.dtd"><!entity x SYSTEM "file:///etc/passwd"><article/>',
        doc("<p>&lol;</p>", doctype='<!DOCTYPE article SYSTEM "a.dtd" [ <!ENTITY lol "lol"> ]>'),
    ],
)
def test_entities_and_internal_subsets_are_refused(data: bytes) -> None:
    with pytest.raises(jats.JatsError):
        jats.to_text(data)


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        ("<article><p>á</p></article>".encode("latin-1"), "UTF-8"),
        (b"<article><p>unclosed</article>", "XML"),
        (b"<article><p>&nbsp;</p></article>", "XML"),
        (b"", "XML"),
    ],
)
def test_invalid_input_is_refused(data: bytes, reason: str) -> None:
    with pytest.raises(jats.JatsError, match=reason):
        jats.to_text(data)


def test_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jats, "MAX_BYTES", 50)
    with pytest.raises(jats.JatsError, match="tamanho"):
        jats.to_text(doc("<p>" + "a" * 60 + "</p>"))


def test_contains_uses_the_same_whitespace_rule() -> None:
    text = jats.to_text(ARTICLE)
    assert jats.contains(text, "RB867515 |   45.3")
    assert jats.contains(text, "Dry matter yield (t ha−1)")
    assert not jats.contains(text, "RB867515 | 45.30")
    assert not jats.contains(text, "   ")
    assert jats.normalize_space(" a\t\n b ") == "a b"
