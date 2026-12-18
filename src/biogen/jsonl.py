"""Linhas de JSONL: o separador é só LF (CRLF tolerado).

`str.splitlines()` também quebra em U+0085, U+2028 e U+2029, que `json.dumps(...,
ensure_ascii=False)` grava sem escape dentro de strings; usá-lo partiria um registro
legítimo ao meio (achado por teste de propriedade na Sprint 8).
"""


def lines(text: str) -> list[str]:
    parts = text.split("\n")
    if parts[-1] == "":
        parts.pop()
    return [p.removesuffix("\r") for p in parts]
