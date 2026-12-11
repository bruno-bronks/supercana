"""INV-15 — o transporte real conecta ao IP validado (sem nova resolução DNS) e usa o
hostname para SNI/verificação. Servidor HTTP local; a camada TLS é substituída por um
contexto falso que só registra o server_hostname (o TLS em si é da stdlib)."""

import socket
import ssl
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from biogen.ingest.http import PinnedTransport, PreparedRequest

SEEN: dict[str, str] = {}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        SEEN["path"] = self.path
        SEEN["host"] = self.headers.get("Host", "")
        SEEN["ua"] = self.headers.get("User-Agent", "")
        body = b"0123456789" * 10
        self.send_response(201)
        self.send_header("X-Test", "Sim")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_a: object) -> None:  # silencioso
        return


@pytest.fixture
def server() -> Iterator[int]:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()
        t.join()


class FakeContext:
    def __init__(self) -> None:
        self.hostnames: list[str | None] = []

    def wrap_socket(self, sock: socket.socket, server_hostname: str | None = None) -> socket.socket:
        self.hostnames.append(server_hostname)
        return sock


def test_connects_to_pinned_ip_with_hostname_for_sni(
    server: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    dials: list[tuple[tuple[str, int], object]] = []
    real = socket.create_connection

    def dial(addr: tuple[str, int], timeout: object = None) -> socket.socket:
        dials.append((addr, timeout))
        return real(("127.0.0.1", server), 5)

    monkeypatch.setattr(socket, "create_connection", dial)
    ctx = FakeContext()
    req = PreparedRequest(
        ip="203.0.113.7",
        host="api.openalex.org",
        target="/works?search=x",
        headers={"User-Agent": "ua-test"},
        timeout=4.0,
        max_bytes=10,
    )
    resp = PinnedTransport(context=ctx).request(req)  # type: ignore[arg-type]
    assert dials == [(("203.0.113.7", 443), 4.0)]
    assert ctx.hostnames == ["api.openalex.org"]
    assert SEEN == {"path": "/works?search=x", "host": "api.openalex.org", "ua": "ua-test"}
    assert resp.status == 201
    assert resp.headers["x-test"] == "Sim"  # chaves em minúsculas
    assert resp.body == b"01234567890"  # lê no máximo max_bytes + 1


def test_default_context_verifies_certificates() -> None:
    ctx = PinnedTransport().context
    assert ctx.verify_mode is ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
