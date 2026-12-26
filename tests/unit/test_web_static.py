"""Arquivos do build do front-end servidos na mesma origem da API (Sprint 11; INV-66, T44)."""

import os
from pathlib import Path

import pytest

from biogen import web_static
from biogen.api import Request, Response, handle
from tests.snapshot_fixture import OPENAPI, SNAP, TOKEN, header

INDEX = b'<!doctype html><script type="module" src="/assets/app.js"></script>'


def build(root: Path, files: dict[str, bytes] | None = None) -> Path:
    files = (
        files
        if files is not None
        else {
            "index.html": INDEX,
            "assets/app.js": b"console.log(1)",
            "assets/app.css": b"body{}",
        }
    )
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return root


def get(
    static: web_static.Static | None, target: str, *, method: str = "GET", auth: bool = False
) -> Response:
    headers = {"authorization": f"Bearer {TOKEN}"} if auth else {}
    return handle(SNAP, TOKEN, Request(method, target, headers), OPENAPI, static=static)


def test_load_maps_root_and_files(tmp_path: Path) -> None:
    static = web_static.load(build(tmp_path))
    assert set(static) == {"/", "/index.html", "/assets/app.js", "/assets/app.css"}
    assert static["/"] == static["/index.html"]
    assert static["/"].content_type == "text/html; charset=utf-8"
    assert static["/assets/app.js"].content_type == "text/javascript; charset=utf-8"
    assert static["/assets/app.css"].body == b"body{}"


def test_index_is_required(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"index\.html"):
        web_static.load(build(tmp_path, {"assets/app.js": b"x"}))


@pytest.mark.parametrize("name", ["assets/app.js.map", ".env", "assets/data.json", "x.php"])
def test_unknown_extension_fails_closed(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match="extensão"):
        web_static.load(build(tmp_path, {"index.html": INDEX, name: b"x"}))


def test_missing_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="diretório"):
        web_static.load(tmp_path / "nao-existe")


def test_size_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = build(tmp_path)
    monkeypatch.setattr(web_static, "MAX_FILE", len(INDEX) - 1)
    with pytest.raises(ValueError, match="arquivo acima"):
        web_static.load(root)
    monkeypatch.setattr(web_static, "MAX_FILE", 10_000)
    monkeypatch.setattr(web_static, "MAX_TOTAL", len(INDEX) + 5)
    with pytest.raises(ValueError, match="build acima"):
        web_static.load(root)


def test_file_count_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(web_static, "MAX_FILES", 2)
    with pytest.raises(ValueError, match="arquivos demais"):
        web_static.load(build(tmp_path))


def test_symlink_is_refused(tmp_path: Path) -> None:
    root = build(tmp_path / "dist")
    outside = tmp_path / "segredo.js"
    outside.write_bytes(b"x")
    try:
        os.symlink(outside, root / "assets" / "link.js")
    except OSError:
        pytest.skip("criar link simbólico exige privilégio neste sistema")
    with pytest.raises(ValueError, match="link"):
        web_static.load(root)


def test_csp_is_strict() -> None:
    csp = web_static.WEB_CSP
    assert csp.startswith("default-src 'none';")
    for directive in (
        "script-src 'self'",
        "style-src 'self'",
        "connect-src 'self'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
        "form-action 'self'",
    ):
        assert directive in csp
    for bad in ("unsafe-inline", "unsafe-eval", "http:", "https:", "data:", "*"):
        assert bad not in csp


def test_static_served_without_token_with_web_csp(tmp_path: Path) -> None:
    static = web_static.load(build(tmp_path))
    r = get(static, "/")
    assert r.status == 200
    assert r.body == INDEX
    assert header(r, "Content-Type") == "text/html; charset=utf-8"
    assert header(r, "Content-Security-Policy") == web_static.WEB_CSP
    assert header(r, "X-Content-Type-Options") == "nosniff"
    assert header(r, "Cache-Control") == "no-store"
    assert header(r, "Cross-Origin-Opener-Policy") == "same-origin"
    assert header(r, "Cross-Origin-Resource-Policy") == "same-origin"
    assert header(r, "Content-Length") == str(len(INDEX))
    js = get(static, "/assets/app.js")
    assert (js.status, header(js, "Content-Type")) == (200, "text/javascript; charset=utf-8")


def test_head_has_no_body(tmp_path: Path) -> None:
    r = get(web_static.load(build(tmp_path)), "/assets/app.js", method="HEAD")
    assert (r.status, r.body, header(r, "Content-Length")) == (200, b"", "14")


@pytest.mark.parametrize(
    "target",
    [
        "/nada",
        "/assets/",
        "/assets/../index.html",
        "/%2e%2e/index.html",
        "/assets/APP.JS",
        "/assets//app.js",
        "/index.html/",
    ],
)
def test_only_exact_build_paths(tmp_path: Path, target: str) -> None:
    r = get(web_static.load(build(tmp_path)), target)
    assert r.status == 404
    assert header(r, "Content-Type") == "application/problem+json; charset=utf-8"


def test_query_on_static_is_refused(tmp_path: Path) -> None:
    assert get(web_static.load(build(tmp_path)), "/?x=1").status == 400


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "OPTIONS"])
def test_static_is_read_only(tmp_path: Path, method: str) -> None:
    assert get(web_static.load(build(tmp_path)), "/", method=method).status == 405


def test_api_still_requires_token_with_static(tmp_path: Path) -> None:
    static = web_static.load(build(tmp_path))
    assert get(static, "/v1/cultivars").status == 401
    assert get(static, "/v1/cultivars", auth=True).status == 200
    assert get(static, "/v1").status == 401  # como antes: token antes da rota
    assert get(static, "/v1", auth=True).status == 404
    assert get(static, "/v1/health").status == 200


def test_without_static_nothing_changes() -> None:
    assert get(None, "/").status == 401
    assert get(None, "/", auth=True).status == 404
    assert get(None, "/index.html", auth=True).status == 404
