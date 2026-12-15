"""Resolução conservadora de nomes de cultivar (INV-30, spec do inventário da Sprint 4).

O campo `cultivar` do ENA é texto livre do submissor. Só caixa, acento e pontuação são
ignorados; nenhum casamento aproximado é feito. Ausência, cruzamento e nome de espécie
nunca viram cultivar nomeada.
"""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

# prefixos do vocabulário de ausência do INSDC (aceitam grafias reais como "not applicaple")
_MISSING_PREFIXES = ("missing", "unknown", "not applic", "not provid", "not collect")
_MISSING_EXACT = frozenset(
    {
        "not collected",
        "not applicable",
        "not provided",
        "restricted access",
        "na",
        "n/a",
        "none",
        "null",
        # termos genéricos sem identidade de cultivar ("Hbrido" é "Híbrido" sem o acento)
        "hybrid",
        "hibrido",
        "hbrido",
        "mixed",
        "sugarcane",
        "sugar cane",
        "cana",
        "cana-de-acucar",
        "cana de acucar",
        "energy cane",
        "hybrid cultivar",
        # material misturado não identifica um clone (revisão científica R-06, R-07)
        "pool",
        "pooled",
        "bulk",
        "mix",
    }
)
_PREFIX = re.compile(r"^(sugar ?cane cultivar|cultivar|cv\.?|var\.)\s+")
MAX_WORDS = 6  # acima disso o campo é descrição livre, não nome
_EPITHETS = frozenset({"officinarum", "spontaneum", "robustum", "barberi", "sinense", "edule"})
_SPECIES = re.compile(r"^(saccharum\b|s\.\s)")
_CROSS = re.compile(r"\sx\s|×")
_SEPARATORS = re.compile(r"[\s/,;+&]+")
_CODE_GROUP = re.compile(r"[A-Z]+\d+")
SHORT_NAME = 4  # chave só de letras com até 4 caracteres: sigla ou prefixo de série (R-06)
# Nomes curtos aceitos só após revisão humana (versionado; vazio até haver revisão).
REVIEWED_SHORT_NAMES: frozenset[str] = frozenset()
_TAXON_CULTIVAR = re.compile(r"^Saccharum hybrid cultivar (.+)$")
_TOKEN = re.compile(r"[A-Z0-9]+")
MIN_CODE = 4
MAX_CODE_TOKENS = 3


class CultivarClass(StrEnum):
    NAMED = "named"
    MISSING = "missing"
    COMPOSITE = "composite"
    SPECIES = "species"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True, slots=True)
class Cultivar:
    cls: CultivarClass
    key: str | None
    raw: str
    origin: str  # cultivar | variety | taxon | none


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def cultivar_key(text: str) -> str:
    """Maiúsculas, sem acento, só [A-Z0-9]."""
    return "".join(_TOKEN.findall(_plain(text).upper()))


def is_code(key: str) -> bool:
    """Código de cultivar: letras e dígitos, com pelo menos MIN_CODE caracteres."""
    return len(key) >= MIN_CODE and any(c.isalpha() for c in key) and any(c.isdigit() for c in key)


_EDGE = "()[]{} .,;:-_'\""


def _is_missing(text: str) -> bool:
    low = text.strip(_EDGE)
    return (
        not low
        or low in _MISSING_EXACT
        or low.startswith(_MISSING_PREFIXES)
        or "=not collected" in low
    )


def classify(text: str | None) -> tuple[CultivarClass, str | None]:
    low = _PREFIX.sub("", _plain(text or "").strip().casefold())
    if _is_missing(low):
        return CultivarClass.MISSING, None
    tokens = [t for t in _SEPARATORS.split(low) if t]
    codes = sum(is_code(cultivar_key(t)) for t in tokens)
    if _CROSS.search(low) or codes > 1 or len(_CODE_GROUP.findall(cultivar_key(low))) > 1:
        return CultivarClass.COMPOSITE, None
    if _SPECIES.match(low) or low in _EPITHETS:
        return CultivarClass.SPECIES, None
    key = cultivar_key(low)
    if not key or key.isdigit() or len(low.split()) > MAX_WORDS:
        return CultivarClass.UNRESOLVED, None
    if key.isalpha() and len(key) <= SHORT_NAME and key not in REVIEWED_SHORT_NAMES:
        return CultivarClass.UNRESOLVED, None
    return CultivarClass.NAMED, key


def resolve(cultivar: str | None, variety: str | None, scientific_name: str | None) -> Cultivar:
    """Primeira fonte não vazia e não ausente, na ordem cultivar → variety → táxon."""
    m = _TAXON_CULTIVAR.match((scientific_name or "").strip())
    sources = [
        ("cultivar", (cultivar or "").strip()),
        ("variety", (variety or "").strip()),
        ("taxon", m.group(1).strip() if m else ""),
    ]
    first_missing: Cultivar | None = None
    for origin, raw in sources:
        if not raw:
            continue
        cls, key = classify(raw)
        if cls is not CultivarClass.MISSING:
            return Cultivar(cls, key, raw, origin)
        if first_missing is None:
            first_missing = Cultivar(cls, None, raw, origin)
    return first_missing or Cultivar(CultivarClass.MISSING, None, "", "none")


def find_codes(title: str, keys: set[str]) -> set[str]:
    """Códigos de cultivar (só `is_code`) citados no título, por 1 a 3 tokens adjacentes."""
    tokens = _TOKEN.findall(_plain(title).upper())
    found: set[str] = set()
    for i in range(len(tokens)):
        for n in range(1, MAX_CODE_TOKENS + 1):
            if i + n > len(tokens):
                break
            joined = "".join(tokens[i : i + n])
            if joined in keys and is_code(joined):
                found.add(joined)
    return found
