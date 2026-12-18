"""Servidor real em 127.0.0.1 (porta efêmera). Sem rede externa; instantâneo sintético."""

import json
import socket
import threading
import time
from collections.abc import Iterator
from http.client import HTTPConnection
from typing import Any

import pytest

from biogen.api import CHALLENGE, make_server
from tests.snapshot_fixture import OPENAPI, SNAP, TOKEN


@pytest.fixture
def server() -> Iterator[tuple[str, int]]:
    srv = make_server(SNAP, TOKEN, "127.0.0.1", 0, OPENAPI)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield "127.0.0.1", srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


Reply = tuple[int, dict[str, str], bytes]


def request(
    addr: tuple[str, int], method: str, target: str, headers: dict[str, str] | None = None
) -> Reply:
    conn = HTTPConnection(*addr, timeout=5)
    try:
        conn.request(method, target, headers=headers or {})
        resp = conn.getresponse()
        return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
    finally:
        conn.close()


AUTH = {"Authorization": f"Bearer {TOKEN}"}


def test_get_with_token(server: tuple[str, int]) -> None:
    status, headers, body = request(server, "GET", "/v1/cultivars?limit=1", AUTH)
    assert status == 200
    assert headers["content-type"] == "application/json; charset=utf-8"
    assert headers["server"] == "biogen"
    assert headers["cache-control"] == "no-store"
    assert json.loads(body)["total"] == 4


def test_unauthorized_and_health(server: tuple[str, int]) -> None:
    status, headers, _ = request(server, "GET", "/v1/metrics")
    assert status == 401
    assert headers["www-authenticate"] == CHALLENGE
    assert request(server, "GET", "/v1/health")[0] == 200


def test_write_methods_rejected(server: tuple[str, int]) -> None:
    for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "BREW"):
        status, headers, body = request(server, method, "/v1/cultivars", AUTH)
        assert status == 405, method
        assert headers["allow"] == "GET, HEAD"
        assert json.loads(body)["status"] == 405


def test_head_has_no_body(server: tuple[str, int]) -> None:
    status, headers, body = request(server, "HEAD", "/v1/cultivars", AUTH)
    assert status == 200
    assert body == b""
    assert int(headers["content-length"]) > 0


def raw(addr: tuple[str, int], payload: bytes) -> bytes:
    with socket.create_connection(addr, timeout=5) as s:
        s.sendall(payload)
        chunks = []
        while chunk := s.recv(65536):
            chunks.append(chunk)
    return b"".join(chunks)


@pytest.mark.parametrize(
    "payload",
    [b"GARBAGE\r\n\r\n", b"GET /v1/health\r\n\r\n", b"GET /v1/health HTTP/9.9\r\n\r\n"],
)
def test_malformed_or_http09_requests_get_full_problem_response(
    server: tuple[str, int], payload: bytes
) -> None:
    head, _, body = raw(server, payload).partition(b"\r\n\r\n")
    assert head.split(b" ")[1] in {b"400", b"505"}
    assert b"Content-Type: application/problem+json" in head
    assert b"X-Content-Type-Options: nosniff" in head
    assert json.loads(body)["status"] == int(head.split(b" ")[1])


def test_request_body_rejected(server: tuple[str, int]) -> None:
    conn = HTTPConnection(*server, timeout=5)
    try:
        conn.request("GET", "/v1/cultivars", body=b"x", headers=AUTH)
        assert conn.getresponse().status == 400
    finally:
        conn.close()


def test_non_loopback_and_weak_token_refused() -> None:
    with pytest.raises(ValueError, match="endereço não permitido"):
        make_server(SNAP, TOKEN, "0.0.0.0", 0, OPENAPI)  # noqa: S104
    with pytest.raises(ValueError, match="BIOGEN_API_TOKEN ausente ou fraco"):
        make_server(SNAP, "curto", "127.0.0.1", 0, OPENAPI)


def test_ipv6_loopback_when_available() -> None:
    if not socket.has_ipv6:
        pytest.skip("IPv6 indisponível")
    try:
        with socket.socket(socket.AF_INET6) as probe:
            probe.bind(("::1", 0))
    except OSError:
        pytest.skip("loopback IPv6 indisponível neste host")
    srv = make_server(SNAP, TOKEN, "::1", 0, OPENAPI)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection("::1", srv.server_address[1], timeout=5)
        assert srv.address_family == socket.AF_INET6
        conn.request("GET", "/v1/health")
        assert conn.getresponse().status == 200
        conn.close()
    finally:
        srv.shutdown()
        srv.server_close()


def test_search_runs_in_server_threads(server: tuple[str, int]) -> None:
    status, _, body = request(server, "GET", "/v1/search?q=sugarcane&k=2", AUTH)
    assert status == 200
    assert len(json.loads(body)["results"]) == 2


def test_request_log_line(server: tuple[str, int], capsys: pytest.CaptureFixture[str]) -> None:
    long_path = "/v1/" + "a" * 300
    request(server, "GET", "/v1/cultivars?limit=1&cursor=segredo", AUTH)
    request(server, "GET", long_path, AUTH)
    lines = capsys.readouterr().err.splitlines()
    first, second = (json.loads(line) for line in lines[-2:])
    assert capsys.readouterr().err == ""
    assert set(first) == {"event", "method", "path", "status", "ms"}
    assert first["event"] == "api.request"
    assert (first["method"], first["path"], first["status"]) == ("GET", "/v1/cultivars", 400)
    assert 0 <= first["ms"] < 5000
    assert isinstance(first["ms"], float)
    assert first["ms"] == round(first["ms"], 2)
    assert second["path"] == long_path[:200]
    assert second["status"] == 404
    assert TOKEN not in "".join(lines)


def test_connection_close_and_bad_content_length(server: tuple[str, int]) -> None:
    _, headers, _ = request(server, "GET", "/v1/health")
    assert headers["connection"] == "close"
    payload = b"GET /v1/health HTTP/1.1\r\nHost: x\r\nContent-Length: abc\r\n\r\n"
    head, _, body = raw(server, payload).partition(b"\r\n\r\n")
    assert head.split(b" ")[1] == b"400"
    assert json.loads(body)["detail"] == "GET e HEAD não aceitam corpo"


def test_parser_error_has_phrase_and_no_allow(server: tuple[str, int]) -> None:
    head, _, body = raw(server, b"GARBAGE\r\n\r\n").partition(b"\r\n\r\n")
    assert b"Allow:" not in head
    assert json.loads(body)["detail"] == "Bad Request"


def test_server_settings() -> None:
    srv = make_server(SNAP, TOKEN, "127.0.0.1", 0, OPENAPI)
    try:
        assert srv.daemon_threads is True
        assert srv.address_family == socket.AF_INET
        assert getattr(srv.RequestHandlerClass, "timeout") == 10  # noqa: B009
    finally:
        srv.server_close()


def test_server_serves_bundled_openapi_by_default() -> None:
    srv = make_server(SNAP, TOKEN, "127.0.0.1", 0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        status, _, body = request(("127.0.0.1", srv.server_address[1]), "GET",
                                  "/v1/openapi.json", AUTH)  # fmt: skip
        assert status == 200
        assert json.loads(body) == OPENAPI
    finally:
        srv.shutdown()
        srv.server_close()


def _serve(**kw: Any) -> tuple[Any, tuple[str, int]]:
    srv = make_server(SNAP, TOKEN, "127.0.0.1", 0, OPENAPI, **kw)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, ("127.0.0.1", srv.server_address[1])


def _idle(addr: tuple[str, int], n: int) -> list[socket.socket]:
    return [socket.create_connection(addr, timeout=5) for _ in range(n)]


def test_connection_cap_answers_503_then_recovers() -> None:
    srv, addr = _serve(max_connections=2)
    idle = _idle(addr, 2)
    try:
        deadline = time.monotonic() + 3
        status = 0
        while time.monotonic() < deadline:  # o servidor aceita as ociosas em segundo plano
            status, headers, body = request(addr, "GET", "/v1/health")
            if status == 503:
                break
            time.sleep(0.05)
        assert status == 503
        assert headers["retry-after"] == "1"
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["content-type"].startswith("application/problem+json")
        assert json.loads(body)["detail"] == "servidor ocupado; tente de novo"
        assert (headers["server"], headers["connection"]) == ("biogen", "close")
        assert request(addr, "GET", "/v1/health")[0] == 503  # a thread recusadora segue viva
    finally:
        for s in idle:
            s.close()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and request(addr, "GET", "/v1/health")[0] != 200:
        time.sleep(0.05)
    assert request(addr, "GET", "/v1/health")[0] == 200
    srv.shutdown()
    srv.server_close()


def test_idle_connection_is_dropped_after_timeout() -> None:
    srv, addr = _serve(timeout=0.5)
    try:
        with socket.create_connection(addr, timeout=5) as s:
            started = time.monotonic()
            assert s.recv(1024) == b""  # servidor fecha sem resposta
            assert time.monotonic() - started < 4
    finally:
        srv.shutdown()
        srv.server_close()


def test_slow_clients_do_not_block_others() -> None:
    srv, addr = _serve()
    idle = _idle(addr, 40)
    try:
        started = time.monotonic()
        status, _, _ = request(addr, "GET", "/v1/cultivars?limit=1", AUTH)
        assert status == 200
        assert time.monotonic() - started < 2
    finally:
        for s in idle:
            s.close()
        srv.shutdown()
        srv.server_close()


def test_server_limits_are_validated() -> None:
    with pytest.raises(ValueError, match=r"^max_connections deve ser ≥ 1$"):
        make_server(SNAP, TOKEN, "127.0.0.1", 0, OPENAPI, max_connections=0)
    with pytest.raises(ValueError, match=r"^timeout deve ser > 0$"):
        make_server(SNAP, TOKEN, "127.0.0.1", 0, OPENAPI, timeout=0)
    make_server(SNAP, TOKEN, "127.0.0.1", 0, OPENAPI, max_connections=1).server_close()


def test_rejector_thread_is_daemon_even_from_a_non_daemon_server() -> None:
    srv = make_server(SNAP, TOKEN, "127.0.0.1", 0, OPENAPI, max_connections=1)
    loop = threading.Thread(target=srv.serve_forever, daemon=False)  # como `biogen api serve`
    loop.start()
    addr = ("127.0.0.1", srv.server_address[1])
    idle = _idle(addr, 1)
    try:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and request(addr, "GET", "/v1/health")[0] != 503:
            time.sleep(0.05)
        rejectors = [t for t in threading.enumerate() if "_reject_loop" in t.name]
        assert rejectors
        assert all(t.daemon for t in rejectors)  # não impede o processo de encerrar
    finally:
        for s in idle:
            s.close()
        srv.shutdown()
        srv.server_close()
        loop.join(5)
