"""API local `/v1`, somente leitura (Sprint 7; INV-42 a INV-45; ADR-0016).

O núcleo `handle` é puro: recebe o instantâneo, o token esperado e a requisição e devolve a
resposta, sem socket nem disco. `serve` só traduz HTTP da biblioteca padrão para `handle`.
"""

import base64
import binascii
import hmac
import ipaddress
import json
import queue
import re
import socket
import sys
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Any, Protocol
from urllib.parse import SplitResult, parse_qsl, unquote, urlsplit

from biogen import web_static
from biogen.inventory_report import brazil_program
from biogen.kg_query import query_mentions
from biogen.search import QueryError
from biogen.snapshot import Snapshot

API_VERSION = "1"
MAX_TARGET = 2048
DEFAULT_LIMIT = 50
MAX_LIMIT = 100
MIN_TOKEN = 32
MAX_ENTITIES = 5
MAX_ENTITY_CHARS = 200
MAX_QUERY_FIELDS = 20
MAX_BODY = 64 * 1024  # corpo de POST (revisão web); acima disso, 413 sem ler
MAX_CONNECTIONS = 64  # conexões simultâneas; excedente recebe 503 (INV-53, T36)
CONNECTION_TIMEOUT = 10.0  # segundos por conexão: limita clientes lentos ou ociosos
BUSY = "servidor ocupado; tente de novo"
REJECT_QUEUE = 128  # recusas pendentes; além disso a conexão é só fechada
REJECT_DRAIN = 0.5  # segundos para descartar o pedido de quem foi recusado
DEFAULT_K = 10
SEARCH_MODES = ("hybrid", "lexical", "vector")
METHODS = ("GET", "HEAD")
ROUTES = (
    "/v1/health",
    "/v1/cultivars",
    "/v1/cultivars/{key}",
    "/v1/evidence/{pub_id}",
    "/v1/graph",
    "/v1/search",
    "/v1/hypotheses",
    "/v1/priorities",
    "/v1/baseline",
    "/v1/gaps",
    "/v1/metrics",
    "/v1/openapi.json",
)
SECURITY_HEADERS = (
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"),
    ("Referrer-Policy", "no-referrer"),
)
# Estáticos da interface (Sprint 11): mesma base, CSP própria e isolamento de origem (INV-66)
STATIC_HEADERS = (
    *(
        (name, web_static.WEB_CSP if name == "Content-Security-Policy" else value)
        for name, value in SECURITY_HEADERS
    ),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
)
AUTH_SCHEME = "Bearer"
CHALLENGE = AUTH_SCHEME + ' realm="biogen"'
JSON = "application/json; charset=utf-8"
PROBLEM = "application/problem+json; charset=utf-8"
_KEY = re.compile(r"[A-Z0-9]+")
_TOKEN = re.compile(r"[\x21-\x7e]+")  # ASCII visível, sem espaço


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, detail: str, headers: tuple[tuple[str, str], ...] = ()):
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.headers = headers


@dataclass(frozen=True, slots=True)
class Request:
    method: str
    target: str
    headers: Mapping[str, str]  # chaves em minúsculas
    body_length: int = 0
    body: bytes = b""  # só lido para POST de até MAX_BODY bytes (Sprint 11)


@dataclass(frozen=True, slots=True)
class Response:
    status: int
    headers: tuple[tuple[str, str], ...]
    body: bytes


class WebRoutes(Protocol):
    """Rotas de sessão da interface (biogen.web_auth; Sprint 11, etapa 4)."""

    def owns(self, path: str) -> bool: ...
    def dispatch(self, req: Request, path: str, query: str) -> Response: ...
    def authenticated(self, req: Request) -> bool: ...


def security_headers() -> tuple[tuple[str, str], ...]:
    return SECURITY_HEADERS


def load_openapi() -> dict[str, Any]:
    text = resources.files("biogen").joinpath("openapi.json").read_text(encoding="utf-8")
    doc: dict[str, Any] = json.loads(text)
    return doc


def check_token(token: str | None) -> str:
    """Token aceito para o servidor subir (INV-43)."""
    if token is None or len(token) < MIN_TOKEN or not _TOKEN.fullmatch(token):
        raise ValueError(
            f"BIOGEN_API_TOKEN ausente ou fraco: mínimo {MIN_TOKEN} caracteres ASCII sem espaço"
        )
    return token


def check_host(host: str) -> str:
    """Só endereço literal de loopback; exposição remota exige TLS e OIDC (fora do escopo)."""
    try:
        ok = ipaddress.ip_address(host).is_loopback
    except ValueError:
        ok = False
    if not ok:
        raise ValueError(f"endereço não permitido: {host!r} (use 127.0.0.1 ou ::1)")
    return host


def _json(obj: object) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


def _response(
    status: int,
    content_type: str,
    body: bytes,
    extra: tuple[tuple[str, str], ...] = (),
    *,
    head: bool = False,
) -> Response:
    headers = (
        ("Content-Type", content_type),
        ("Content-Length", str(len(body))),
        *SECURITY_HEADERS,
        *extra,
    )
    return Response(status, headers, b"" if head else body)


def problem(
    status: HTTPStatus, detail: str, extra: tuple[tuple[str, str], ...] = (), *, head: bool = False
) -> Response:
    body = {"type": "about:blank", "title": status.phrase, "status": int(status), "detail": detail}
    return _response(int(status), PROBLEM, _json(body), extra, head=head)


def _params(query: str, allowed: Mapping[str, bool]) -> dict[str, list[str]]:
    """`allowed`: nome → aceita repetição. Desconhecido ou repetido sem permissão → 400."""
    if not query:
        return {}
    try:
        pairs = parse_qsl(
            query, keep_blank_values=True, strict_parsing=True, max_num_fields=MAX_QUERY_FIELDS
        )
    except ValueError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, "consulta malformada") from exc
    out: dict[str, list[str]] = {}
    for name, value in pairs:
        if name not in allowed:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"parâmetro desconhecido: {name[:64]}")
        if name in out and not allowed[name]:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"parâmetro repetido: {name}")
        out.setdefault(name, []).append(value)
    return out


def _int(params: Mapping[str, list[str]], name: str, default: int, low: int, high: int) -> int:
    if name not in params:
        return default
    raw = params[name][0]
    if not raw.isascii() or not raw.isdigit() or not low <= int(raw) <= high:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"{name} deve ser inteiro entre {low} e {high}")
    return int(raw)


def encode_cursor(key: str) -> str:
    return base64.urlsafe_b64encode(key.encode("ascii")).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> str:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        key = raw.decode("ascii")
    except (binascii.Error, ValueError) as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, "cursor inválido") from exc
    if not _KEY.fullmatch(key) or encode_cursor(key) != cursor:
        raise ApiError(HTTPStatus.BAD_REQUEST, "cursor inválido")
    return key


def cultivar_summary(key: str, c: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "key": key,
        "variants": list(c["variants"]),
        "samples": c["samples"],
        "assemblies": len(c["assemblies"]),
        "runs": sum(c["runs"].values()),
        "genotype": c["genotype"],
        "expression": c["expression"],
        "literature": len(c["literature"]),
        "observations": len(c["observations"]),
        "brazil_program": brazil_program(key),
    }


def _cultivars(snap: Snapshot, params: Mapping[str, list[str]]) -> dict[str, Any]:
    limit = _int(params, "limit", DEFAULT_LIMIT, 1, MAX_LIMIT)
    cultivars = snap.report["cultivars"]
    keys = sorted(cultivars)
    if "genotype" in params:
        flag = params["genotype"][0]
        if flag not in {"true", "false"}:
            raise ApiError(HTTPStatus.BAD_REQUEST, "genotype deve ser true ou false")
        keys = [k for k in keys if cultivars[k]["genotype"] is (flag == "true")]
    if "cursor" in params:
        after = decode_cursor(params["cursor"][0])
        keys_after = [k for k in keys if k > after]
    else:
        keys_after = keys
    page = keys_after[:limit]
    more = len(keys_after) > limit
    return {
        "snapshot_id": snap.snapshot_id,
        "total": len(keys),
        "items": [cultivar_summary(k, cultivars[k]) for k in page],
        "next_cursor": encode_cursor(page[-1]) if more else None,
    }


def _search(snap: Snapshot, params: Mapping[str, list[str]]) -> dict[str, Any]:
    if "q" not in params:
        raise ApiError(HTTPStatus.BAD_REQUEST, "parâmetro obrigatório: q")
    mode = params.get("mode", ["hybrid"])[0]
    if mode not in SEARCH_MODES:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"mode deve ser um de: {', '.join(SEARCH_MODES)}")
    k = _int(params, "k", DEFAULT_K, 1, 50)
    try:
        hits = snap.searcher.search(params["q"][0], k, mode)
    except QueryError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc)) from exc
    results = [
        {
            "rank": i,
            "publication": h.doc_id,
            "title": snap.searcher.docs[h.doc_id].title,
            "score": round(h.score, 6),
        }
        for i, h in enumerate(hits, 1)
    ]
    return {"snapshot_id": snap.snapshot_id, "mode": mode, "results": results}


def _graph(snap: Snapshot, params: Mapping[str, list[str]]) -> dict[str, Any]:
    ids = params.get("entity_id", [])
    if not 1 <= len(ids) <= MAX_ENTITIES or any(not i or len(i) > MAX_ENTITY_CHARS for i in ids):
        raise ApiError(
            HTTPStatus.BAD_REQUEST,
            f"entity_id: de 1 a {MAX_ENTITIES} valores com 1 a {MAX_ENTITY_CHARS} caracteres",
        )
    if snap.graph is None:
        raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, "grafo não construído (biogen kg build)")
    return {"snapshot_id": snap.snapshot_id, "data": query_mentions(snap.graph, ids)}


def _evidence(snap: Snapshot, pub_id: str) -> dict[str, Any]:
    pub = snap.publications.get(pub_id)
    if pub is None:
        raise ApiError(HTTPStatus.NOT_FOUND, "publicação não encontrada")
    cited = [h["id"] for h in snap.hypotheses if pub_id in h["evidence"]]
    return {"snapshot_id": snap.snapshot_id, "data": {**pub, "cited_by_hypotheses": cited}}


def _cultivar(snap: Snapshot, key: str) -> dict[str, Any]:
    c = snap.report["cultivars"].get(key)
    if c is None:
        raise ApiError(HTTPStatus.NOT_FOUND, "cultivar não encontrada")
    return {
        "snapshot_id": snap.snapshot_id,
        "data": {**cultivar_summary(key, c), "detail": dict(c)},
    }


def _wrap(snap: Snapshot, data: object) -> dict[str, Any]:
    return {"snapshot_id": snap.snapshot_id, "data": data}


Handler = Callable[[Snapshot, Mapping[str, list[str]]], object]

_COLLECTIONS: dict[str, tuple[Mapping[str, bool], Handler]] = {
    "cultivars": ({"limit": False, "cursor": False, "genotype": False}, _cultivars),
    "search": ({"q": False, "k": False, "mode": False}, _search),
    "graph": ({"entity_id": True}, _graph),
    "hypotheses": (
        {},
        lambda s, _p: _wrap(s, {"status": s.hypotheses_status, "items": list(s.hypotheses)}),
    ),
    "priorities": ({}, lambda s, _p: _wrap(s, s.priorities)),
    "baseline": ({}, lambda s, _p: _wrap(s, s.baseline)),
    "gaps": (
        {},
        lambda s, _p: _wrap(
            s,
            {
                "summary": s.report["summary"],
                "gaps": s.report["gaps"],
                "caveats": s.report["caveats"],
            },
        ),
    ),
    "metrics": ({}, lambda s, _p: _wrap(s, {**s.metrics, "snapshot_built_at": s.built_at})),
}


def _segments(path: str) -> list[str]:
    if not path.startswith("/v1/"):
        raise ApiError(HTTPStatus.NOT_FOUND, "rota não encontrada")
    raw = path[len("/v1/") :].split("/")
    if any(not s for s in raw):
        raise ApiError(HTTPStatus.NOT_FOUND, "rota não encontrada")
    try:
        return [unquote(s, errors="strict") for s in raw]
    except UnicodeDecodeError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, "codificação inválida no caminho") from exc


def _authorized(token: str, header: str | None) -> bool:
    prefix = AUTH_SCHEME + " "
    if header is None or not header.startswith(prefix):
        return False
    given = header[len(prefix) :]
    return hmac.compare_digest(given.encode("utf-8"), token.encode("utf-8"))


def _check_request(req: Request) -> SplitResult:
    """Regras de método, tamanho, corpo e forma do alvo, comuns à API e aos estáticos."""
    if req.method not in METHODS:
        raise ApiError(
            HTTPStatus.METHOD_NOT_ALLOWED, "API somente leitura", (("Allow", ", ".join(METHODS)),)
        )
    return _check_target(req)


def _check_target(req: Request, *, allow_body: bool = False) -> SplitResult:
    """Tamanho, corpo e forma de origem do alvo (todas as rotas)."""
    if len(req.target.encode("utf-8")) > MAX_TARGET:
        raise ApiError(HTTPStatus.REQUEST_URI_TOO_LONG, f"alvo acima de {MAX_TARGET} bytes")
    if "transfer-encoding" in req.headers:
        raise ApiError(HTTPStatus.BAD_REQUEST, "transfer-encoding não aceito")
    if (req.body_length or req.body) and not allow_body:
        raise ApiError(HTTPStatus.BAD_REQUEST, "GET e HEAD não aceitam corpo")
    if not req.target.startswith("/") or req.target.startswith("//"):
        # forma absoluta (de proxy) ou com autoridade: este servidor não é proxy (T32)
        raise ApiError(HTTPStatus.BAD_REQUEST, "alvo deve estar na forma de origem")
    return urlsplit(req.target)


def _is_api(path: str) -> bool:
    return path == "/v1" or path.startswith("/v1/")


def _static(static: web_static.Static, split: SplitResult, *, head: bool) -> Response:
    """Arquivo do build por caminho exato, sem token (não contém dados), com CSP da interface."""
    _params(split.query, {})
    asset = static.get(split.path)
    if asset is None:
        raise ApiError(HTTPStatus.NOT_FOUND, "rota não encontrada")
    headers = (
        ("Content-Type", asset.content_type),
        ("Content-Length", str(len(asset.body))),
        *STATIC_HEADERS,
    )
    return Response(200, headers, b"" if head else asset.body)


def _route(
    snap: Snapshot,
    token: str,
    req: Request,
    openapi: Mapping[str, Any],
    *,
    session_ok: bool = False,
) -> object:
    split = _check_request(req)
    if split.path == "/v1/health":
        _params(split.query, {})
        return {"status": "ok", "api_version": API_VERSION}
    if not (session_ok or _authorized(token, req.headers.get("authorization"))):
        raise ApiError(
            HTTPStatus.UNAUTHORIZED,
            "token portador ausente ou inválido",
            (("WWW-Authenticate", CHALLENGE),),
        )
    seg = _segments(split.path)
    if len(seg) == 1 and seg[0] in _COLLECTIONS:
        allowed, fn = _COLLECTIONS[seg[0]]
        return fn(snap, _params(split.query, allowed))
    if seg == ["openapi.json"]:
        _params(split.query, {})
        return openapi
    if len(seg) == 2 and seg[0] in {"cultivars", "evidence"}:
        _params(split.query, {})
        return _cultivar(snap, seg[1]) if seg[0] == "cultivars" else _evidence(snap, seg[1])
    raise ApiError(HTTPStatus.NOT_FOUND, "rota não encontrada")


def handle(  # noqa: PLR0913  # extras só nomeados, com padrão desligado
    snap: Snapshot,
    token: str,
    req: Request,
    openapi: Mapping[str, Any],
    *,
    static: web_static.Static | None = None,
    web: WebRoutes | None = None,
) -> Response:
    head = req.method == "HEAD"
    try:
        session_ok = False
        if web is not None:
            split = _check_target(req, allow_body=True)  # cada rota web decide sobre o corpo
            if web.owns(split.path):
                return web.dispatch(req, split.path, split.query)
            session_ok = web.authenticated(req)
        if static is not None:
            split = _check_request(req)
            if not _is_api(split.path):
                return _static(static, split, head=head)
        body = _route(snap, token, req, openapi, session_ok=session_ok)
        return _response(200, JSON, _json(body), head=head)
    except ApiError as exc:
        return problem(exc.status, exc.detail, exc.headers, head=head)
    except Exception:  # nunca vaza rastro de pilha (INV-44)
        return problem(HTTPStatus.INTERNAL_SERVER_ERROR, "erro interno", head=head)


def _log(event: Mapping[str, object]) -> None:
    sys.stderr.write(json.dumps(event, ensure_ascii=False) + "\n")


def make_handler(  # noqa: PLR0913  # extras só nomeados, com padrão desligado
    snap: Snapshot,
    token: str,
    openapi: Mapping[str, Any],
    timeout: float = CONNECTION_TIMEOUT,
    *,
    static: web_static.Static | None = None,
    web: WebRoutes | None = None,
) -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        server_version = "biogen"
        sys_version = ""

        def version_string(self) -> str:
            return "biogen"  # sem versão de Python nem do servidor

        def _dispatch(self) -> None:
            started = time.perf_counter()
            if self.request_version == "HTTP/0.9":
                # HTTP/0.9 não tem cabeçalhos: a resposta sairia sem os de segurança
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 1
            headers = {k.lower(): v for k, v in self.headers.items()}
            if length > MAX_BODY:
                self._write(
                    problem(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"corpo acima de {MAX_BODY} bytes")
                )
                return
            body = self.rfile.read(length) if self.command == "POST" and length > 0 else b""
            req = Request(self.command, self.path, headers, length, body)
            resp = handle(snap, token, req, openapi, static=static, web=web)
            self._write(resp)
            _log(
                {
                    "event": "api.request",
                    "method": self.command,
                    "path": urlsplit(self.path).path[:200],
                    "status": resp.status,
                    "ms": round((time.perf_counter() - started) * 1000, 2),
                }
            )

        def _write(self, resp: Response) -> None:
            self.send_response(resp.status)
            for name, value in resp.headers:
                self.send_header(name, value)
            self.send_header("Connection", "close")
            self.end_headers()
            if resp.body:
                self.wfile.write(resp.body)
            self.close_connection = True

        def send_error(
            self, code: int, message: str | None = None, explain: str | None = None
        ) -> None:
            """Erros do próprio parser HTTP também saem como problem+json."""
            del message, explain
            if self.request_version == "HTTP/0.9":
                self.request_version = "HTTP/1.0"  # sempre com linha de status e cabeçalhos
            status = HTTPStatus(code)
            if status == HTTPStatus.NOT_IMPLEMENTED:
                status = HTTPStatus.METHOD_NOT_ALLOWED
            extra = (("Allow", ", ".join(METHODS)),) if status == 405 else ()
            self._write(problem(status, status.phrase, extra))

        def log_message(self, format: str, *args: Any) -> None:
            """Silencia o log padrão (traria o alvo inteiro); `_dispatch` registra em JSON."""

        do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = _dispatch
        do_OPTIONS = do_TRACE = do_CONNECT = _dispatch

    _Handler.timeout = timeout
    return _Handler


def busy_response() -> bytes:
    """503 completo (status, cabeçalhos de segurança, problem+json), sem ler a requisição."""
    resp = problem(HTTPStatus.SERVICE_UNAVAILABLE, BUSY, (("Retry-After", "1"),))
    head = [f"HTTP/1.1 {resp.status} {HTTPStatus(resp.status).phrase}", "Server: biogen"]
    head += [f"{name}: {value}" for name, value in resp.headers]
    head.append("Connection: close")
    return ("\r\n".join(head) + "\r\n\r\n").encode("latin-1") + resp.body


def _reject(conn: socket.socket) -> None:
    """Envia 503, fecha a escrita e descarta o pedido não lido (evita RST que apaga a resposta)."""
    try:
        conn.settimeout(REJECT_DRAIN)
        conn.sendall(busy_response())
        conn.shutdown(socket.SHUT_WR)
        deadline = time.monotonic() + REJECT_DRAIN
        while time.monotonic() < deadline and conn.recv(65536):
            pass
    except OSError:
        pass
    finally:
        conn.close()


def _reject_loop(rejects: "queue.Queue[socket.socket]") -> None:
    while True:
        _reject(rejects.get())


def make_server(  # noqa: PLR0913  # limites nomeados, com padrão seguro
    snap: Snapshot,
    token: str,
    host: str,
    port: int,
    openapi: Mapping[str, Any] | None = None,
    *,
    max_connections: int = MAX_CONNECTIONS,
    timeout: float = CONNECTION_TIMEOUT,
    static: web_static.Static | None = None,
    web: WebRoutes | None = None,
) -> ThreadingHTTPServer:
    check_host(host)
    check_token(token)
    if max_connections < 1:
        raise ValueError("max_connections deve ser ≥ 1")
    if not timeout > 0:
        raise ValueError("timeout deve ser > 0")
    slots = threading.BoundedSemaphore(max_connections)
    rejects: queue.Queue[socket.socket] = queue.Queue(maxsize=REJECT_QUEUE)
    rejector: list[threading.Thread] = []

    def _ensure_rejector() -> None:
        if not rejector:
            rejector.append(threading.Thread(target=_reject_loop, args=(rejects,), daemon=True))
            rejector[0].start()

    class _Server(ThreadingHTTPServer):
        daemon_threads = True
        address_family = (
            socket.AF_INET6 if ipaddress.ip_address(host).version == 6 else socket.AF_INET
        )

        def process_request(self, request: Any, client_address: Any) -> None:
            if not slots.acquire(blocking=False):  # INV-53: excedente não chega ao núcleo
                try:
                    rejects.put_nowait(request)
                except queue.Full:
                    self.shutdown_request(request)
                else:
                    _ensure_rejector()
                return
            try:
                super().process_request(request, client_address)
            except BaseException:
                slots.release()
                raise

        def process_request_thread(self, request: Any, client_address: Any) -> None:
            try:
                super().process_request_thread(request, client_address)
            finally:
                slots.release()

    handler = make_handler(snap, token, openapi or load_openapi(), timeout, static=static, web=web)
    return _Server((host, port), handler)
