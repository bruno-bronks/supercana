"""Texto normalizado de artigo JATS (Sprint 10; INV-58, T40).

O XML vem de fonte externa e é dado não confiável. Declaração de entidade e subconjunto
interno de DOCTYPE são recusados antes da análise; a DTD externa nunca é buscada (o
analisador da stdlib não carrega recursos externos). Saída: uma linha por bloco (título,
parágrafo, rótulo, palavra-chave) e por linha de tabela, com células separadas por " | ".
"""

import re
import xml.etree.ElementTree as ET  # nosec B405 - entrada pré-filtrada: sem ENTITY nem subconjunto

MAX_BYTES = 20_000_000
CELL_SEPARATOR = " | "
_BLOCKS = frozenset({"article-title", "title", "p", "label", "kwd"})
_CELLS = frozenset({"td", "th"})
_ENTITY = re.compile(r"<!ENTITY", re.IGNORECASE)
_INTERNAL_SUBSET = re.compile(r"<!DOCTYPE[^>\[]*\[", re.IGNORECASE)
_SPACE = re.compile(r"\s+")


class JatsError(ValueError):
    pass


def normalize_space(text: str) -> str:
    return _SPACE.sub(" ", text).strip()


def contains(text: str, excerpt: str) -> bool:
    """`excerpt`, com espaços colapsados, é subsequência literal de `text`."""
    needle = normalize_space(excerpt)
    return bool(needle) and needle in text


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _separate(tag: str) -> bool:
    """Elemento com linha própria: não entra no texto do bloco que o contém."""
    return tag in _BLOCKS or tag in {"tr", "table-wrap", "table"}


def _inline(el: ET.Element) -> str:
    parts = [el.text or ""]
    for child in el:
        if not _separate(_local(child.tag)):
            parts.append(_inline(child))
        parts.append(child.tail or "")
    return "".join(parts)


def _walk(el: ET.Element, out: list[str]) -> None:
    tag = _local(el.tag)
    if tag == "tr":
        cells = [normalize_space("".join(c.itertext())) for c in el if _local(c.tag) in _CELLS]
        out.append(CELL_SEPARATOR.join(cells))
        return
    if tag in _BLOCKS:
        out.append(normalize_space(_inline(el)))
    for child in el:
        _walk(child, out)


def to_text(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise JatsError("XML excede o tamanho máximo")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise JatsError("XML não está em UTF-8") from None
    if _ENTITY.search(text) or _INTERNAL_SUBSET.search(text):
        raise JatsError("XML com declaração de entidade ou subconjunto interno")
    try:
        root = ET.fromstring(data)  # noqa: S314  # nosec B314 - pré-filtrado acima (INV-58)
    except ET.ParseError:
        raise JatsError("XML inválido") from None
    out: list[str] = []
    _walk(root, out)
    return "\n".join(line for line in out if line)
