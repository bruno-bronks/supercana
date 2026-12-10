"""Normalização de identificadores bibliográficos (RF01)."""

import re
import unicodedata

_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", re.I)
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")
_PMID_URL = re.compile(r"^https?://pubmed\.ncbi\.nlm\.nih\.gov/(\d+)/?$", re.I)
_PMID_PREFIX = re.compile(r"^pmid:\s*", re.I)


def normalize_doi(raw: str | None) -> str | None:
    if raw is None or any(c in raw for c in "\r\n\t"):
        return None
    value = _DOI_PREFIX.sub("", raw.strip()).lower()
    return value if _DOI.match(value) else None


def normalize_pmid(raw: str | None) -> str | None:
    if raw is None:
        return None
    value = raw.strip()
    m = _PMID_URL.match(value)
    if m:
        value = m.group(1)
    value = _PMID_PREFIX.sub("", value)
    if not value.isascii() or not value.isdigit():
        return None
    value = value.lstrip("0")
    return value or None


def title_key(title: str) -> str:
    """Chave de deduplicação: sem acento, caixa, pontuação nem espaços extras."""
    text = unicodedata.normalize("NFKD", title)
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    text = re.sub(r"[\W_]+", " ", text)
    return " ".join(text.split())
