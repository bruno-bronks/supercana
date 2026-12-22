"""Propriedades da curadoria (Sprint 10; INV-57, INV-58)."""

from decimal import Decimal
from xml.sax.saxutils import escape

from hypothesis import given
from hypothesis import strategies as st

from biogen import curation, jats

WORDS = st.text(alphabet="abcdefghijklmnopqrstuvwxyzABC0123456789.,;:()%-", min_size=1, max_size=12)
PARAGRAPH = st.lists(WORDS, min_size=3, max_size=20).map(" ".join)


def article(paragraphs: list[str]) -> bytes:
    body = "".join(f"<p>{escape(p)}</p>" for p in paragraphs)
    return f"<article><body>{body}</body></article>".encode()


@given(st.lists(PARAGRAPH, min_size=1, max_size=5), st.data())
def test_every_literal_slice_of_a_paragraph_is_found(
    paragraphs: list[str], data: st.DataObject
) -> None:
    text = jats.to_text(article(paragraphs))
    assert text == jats.to_text(article(paragraphs))  # determinístico
    words = data.draw(st.sampled_from(paragraphs)).split()
    i = data.draw(st.integers(0, len(words) - 1))
    j = data.draw(st.integers(i + 1, len(words)))
    assert jats.contains(text, "  \n".join(words[i:j]))  # espaços diferentes não importam


@given(st.lists(PARAGRAPH, min_size=1, max_size=5), WORDS)
def test_text_with_a_foreign_character_is_never_found(paragraphs: list[str], word: str) -> None:
    text = jats.to_text(article(paragraphs))
    assert not jats.contains(text, word + "§")


@given(
    st.decimals(min_value=0, max_value=10_000, places=2, allow_nan=False, allow_infinity=False),
    st.sampled_from([".", ","]),
    st.sampled_from(["", "0"]),
)
def test_written_value_is_found_with_either_decimal_mark(
    value: Decimal, mark: str, pad: str
) -> None:
    written = f"{value:.2f}{pad}".replace(".", mark)
    assert curation.value_in(f"RB867515 | {written} | x", float(value))


@given(
    st.decimals(min_value=0, max_value=10_000, places=2, allow_nan=False, allow_infinity=False),
    st.decimals(min_value=Decimal("0.01"), max_value=100, places=2),
)
def test_a_different_value_is_never_found(value: Decimal, delta: Decimal) -> None:
    assert not curation.value_in(f"cultivar | {value:.2f}", float(value + delta))


@given(st.from_regex(r"[A-Z]{2,4}[0-9]{4,8}", fullmatch=True), st.integers(1, 9))
def test_code_with_an_extra_digit_is_not_the_same_cultivar(code: str, digit: int) -> None:
    assert curation.mentions(f"{code} | 1.0", code)
    assert not curation.mentions(f"{code}{digit} | 1.0", code)
