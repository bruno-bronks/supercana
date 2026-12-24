"""Build do front-end (`web/dist`) carregado na memória para a API servir na mesma origem.

Sprint 11 (docs/specs/web-interface.md; INV-66, T44, ADR-0021). A carga falha fechada: link
simbólico, extensão fora da lista, arquivo grande demais ou ausência de `index.html` impedem o
servidor de subir. Só caminhos exatos do build são servidos; não há normalização de caminho.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

WEB_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}
MAX_FILE = 5 * 1024 * 1024
MAX_TOTAL = 20 * 1024 * 1024
MAX_FILES = 200


@dataclass(frozen=True, slots=True)
class Asset:
    content_type: str
    body: bytes


Static = Mapping[str, Asset]


def load(root: Path) -> dict[str, Asset]:
    """Caminho servido (`/assets/x.js`) → conteúdo; `/` aponta para `index.html`."""
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"diretório do build não encontrado: {root}")
    found: dict[str, Asset] = {}
    total = 0
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"link simbólico no build: {path.relative_to(root).as_posix()}")
        if path.is_dir():
            continue
        rel = path.relative_to(root).as_posix()
        content_type = TYPES.get(path.suffix)
        if content_type is None:
            raise ValueError(f"extensão não permitida no build: {rel}")
        size = path.stat().st_size
        if size > MAX_FILE:
            raise ValueError(f"arquivo acima de {MAX_FILE} bytes: {rel}")
        total += size
        if total > MAX_TOTAL:
            raise ValueError(f"build acima de {MAX_TOTAL} bytes")
        if len(found) >= MAX_FILES:
            raise ValueError(f"arquivos demais no build (máximo {MAX_FILES})")
        found["/" + rel] = Asset(content_type, path.read_bytes())
    if "/index.html" not in found:
        raise ValueError("index.html ausente no build")
    found["/"] = found["/index.html"]
    return found
