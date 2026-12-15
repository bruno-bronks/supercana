"""INV-30 — resolução de cultivar conservadora (casos reais do campo `cultivar` do ENA)."""

import pytest

from biogen.cultivar import (
    CultivarClass,
    classify,
    cultivar_key,
    find_codes,
    is_code,
    resolve,
)

C = CultivarClass


@pytest.mark.parametrize(
    ("raw", "cls", "key"),
    [
        ("SP80-3280", C.NAMED, "SP803280"),
        ("SP803280", C.NAMED, "SP803280"),
        ("SP 80-3280", C.NAMED, "SP803280"),
        ("Co 86032", C.NAMED, "CO86032"),
        ("Zhongzhe No.2", C.NAMED, "ZHONGZHENO2"),
        ("S.225/08", C.NAMED, "S22508"),
        ("Badila", C.NAMED, "BADILA"),
        ("Hbrido", C.MISSING, None),
        ("(mixed)", C.MISSING, None),
        ("Híbrido", C.MISSING, None),
        ("hybrid", C.MISSING, None),
        ("missing", C.MISSING, None),
        ("missing: reporting level term", C.MISSING, None),
        ("Not applicable", C.MISSING, None),
        ("not collected", C.MISSING, None),
        ("restricted access", C.MISSING, None),
        ("cultivar551=not collected", C.MISSING, None),
        ("UNKNOWN (1995: R45-P109)", C.MISSING, None),
        ("Unknown (2009- R37-P056)", C.MISSING, None),
        ("", C.MISSING, None),
        ("   ", C.MISSING, None),
        ("F2 LA-Purple X US56-14-4", C.COMPOSITE, None),
        ("SP80-87432 PB5211 x P57150-4", C.COMPOSITE, None),
        ("SP83-5077 SP80-185 SP87-396", C.COMPOSITE, None),
        ("RB72454 × SP80-1842", C.COMPOSITE, None),
        ("Saccharum officinarum L.", C.SPECIES, None),
        ("S. spontaneum", C.SPECIES, None),
        ("spontaneum", C.SPECIES, None),
        ("---", C.MISSING, None),
        ("?!", C.UNRESOLVED, None),
        ("Sugarcane", C.MISSING, None),
        ("sugar cane", C.MISSING, None),
        ("Sugarcane cultivar ROC22", C.NAMED, "ROC22"),
        ("cv. RB867515", C.NAMED, "RB867515"),
        ("099006", C.UNRESOLVED, None),
        (
            "The Narenga CK1 were watered sufficiently in a controlled environment",
            C.UNRESOLVED,
            None,
        ),
    ],
)
def test_classify_real_values(raw: str, cls: CultivarClass, key: str | None) -> None:
    assert classify(raw) == (cls, key)


def test_key_ignores_case_accents_and_punctuation_only() -> None:
    assert cultivar_key("rb-86 7515") == cultivar_key("RB867515") == "RB867515"
    assert cultivar_key("Ç-1") == "C1"
    assert cultivar_key("RB867515") != cultivar_key("RB867516")  # dígito diferente: outra cultivar


def test_resolve_precedence_cultivar_variety_taxon() -> None:
    r = resolve("SP80-3280", "", "Saccharum hybrid cultivar R570")
    assert (r.cls, r.key, r.origin, r.raw) == (C.NAMED, "SP803280", "cultivar", "SP80-3280")
    r = resolve("missing", "RB867515", "Saccharum hybrid cultivar")
    assert (r.key, r.origin) == ("RB867515", "variety")
    r = resolve("", None, "Saccharum hybrid cultivar SP80-3280")
    assert (r.cls, r.key, r.origin) == (C.NAMED, "SP803280", "taxon")
    r = resolve(None, None, "Saccharum officinarum")
    assert (r.cls, r.key, r.origin, r.raw) == (C.MISSING, None, "none", "")


def test_ambiguity_in_cultivar_field_is_not_hidden_by_taxon() -> None:
    r = resolve("F2 LA-Purple X US56-14-4", None, "Saccharum hybrid cultivar SP80-3280")
    assert (r.cls, r.origin) == (C.COMPOSITE, "cultivar")


def test_missing_cultivar_keeps_first_missing_text() -> None:
    r = resolve("missing", "not collected", "Saccharum hybrid cultivar (mixed)")
    assert (r.cls, r.origin, r.raw) == (C.MISSING, "cultivar", "missing")


def test_is_code_requires_letters_digits_and_length() -> None:
    assert is_code("SP803280")
    assert is_code("R570")
    assert not is_code("BADILA")
    assert not is_code("123456")
    assert not is_code("CO2")


def test_find_codes_in_title_tokens() -> None:
    keys = {"SP803280", "RB867515", "R570", "BADILA", "CO86032"}
    title = "Transcriptome of SP80-3280 and RB 86-7515 under drought; R570 genome; Co 86032"
    assert find_codes(title, keys) == {"SP803280", "RB867515", "R570", "CO86032"}
    assert find_codes("Badila canes from China", keys) == set()  # nomes só alfabéticos: não
    assert find_codes("SP80 3280X", keys) == set()  # token diferente não casa por pedaço
    assert find_codes("", keys) == set()


def test_word_limit_is_inclusive() -> None:
    assert classify("one two three four five six") == (C.NAMED, "ONETWOTHREEFOURFIVESIX")
    assert classify("one two three four five six seven") == (C.UNRESOLVED, None)


def test_codes_join_at_most_three_tokens() -> None:
    assert find_codes("R 86 7", {"R867"}) == {"R867"}
    assert find_codes("R 8 6 7", {"R867"}) == set()
