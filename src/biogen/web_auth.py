"""Rotas de autenticação da interface web: login OIDC, step-up com passkey, sessão e saída.

Sprint 11, etapa 4 (INV-62, INV-63; T42, T43; ADR-0022). `api.handle` delega a este módulo as
rotas `/auth/*` e `/v1/session` e pergunta se a requisição tem sessão válida. Escritas exigem
sessão, token anti-CSRF no cabeçalho `X-CSRF-Token`, `Origin` igual à origem da interface e, se
presente, `Sec-Fetch-Site: same-origin`. Redirecionamentos só para destinos fixos (sem open
redirect). Eventos de auditoria nunca contêm o token.
"""

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from biogen import oidc
from biogen import web_session as ws
from biogen.api import JSON, ApiError, Request, Response, security_headers
from biogen.web_review import CurationStore, ReviewError

MAX_BACK_CHANNEL = 64 * 1024
BACK_CHANNEL_TIMEOUT = 10.0
JWKS_MIN_REFRESH = 300  # segundos entre recargas do JWKS por kid desconhecido
AFTER_LOGIN = "/#/"
AFTER_STEPUP = "/#/curadoria"
CSRF_HEADER = "x-csrf-token"
MAX_REVIEW_BODY = 64 * 1024
REVIEW_FIELDS = {"draft", "draft_sha256", "decisions"}
NEED_STEPUP = "confirme com a passkey (step-up) antes de enviar o lote"
_CALLBACK_REQUIRED = {"state"}
_CALLBACK_OPTIONAL = {"code", "error", "error_description", "session_state", "iss"}
Events = Callable[[str, dict[str, object]], None]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # canal de retorno nunca segue redirecionamento


def _open(req: urllib.request.Request) -> tuple[int, bytes]:
    oidc.check_back_channel(req.full_url)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=BACK_CHANNEL_TIMEOUT) as resp:  # nosec B310 - URL conferida
            return int(resp.status), resp.read(MAX_BACK_CHANNEL + 1)[:MAX_BACK_CHANNEL]
    except urllib.error.HTTPError as exc:
        return int(exc.code), b""


def http_post(url: str, form: dict[str, str]) -> tuple[int, bytes]:
    data = urlencode(form).encode("ascii")
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
    return _open(urllib.request.Request(url, data=data, headers=headers, method="POST"))  # noqa: S310


def http_get_json(url: str) -> dict[str, Any]:
    status, raw = _open(urllib.request.Request(url, headers={"Accept": "application/json"}))  # noqa: S310
    if status != 200:
        raise ValueError(f"JWKS indisponível (HTTP {status})")
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise ValueError("JWKS não é objeto JSON")
    return doc


class KeySource:
    """JWKS do provedor: carregado na primeira necessidade, recarregado por kid desconhecido."""

    def __init__(
        self,
        fetch: Callable[[], Mapping[str, Any]],
        clock: Callable[[], float] = time.monotonic,
        min_refresh: float = JWKS_MIN_REFRESH,
    ) -> None:
        self._fetch = fetch
        self._clock = clock
        self._min = min_refresh
        self._keys: dict[str, tuple[str, oidc.PublicKey]] | None = None
        self._refreshed: float | None = None

    def keys(self) -> dict[str, tuple[str, oidc.PublicKey]]:
        if self._keys is None:
            self._keys = oidc.load_jwks(self._fetch())
        return self._keys

    def refresh(self) -> bool:
        now = self._clock()
        if self._refreshed is not None and now - self._refreshed < self._min:
            return False
        self._refreshed = now
        self._keys = oidc.load_jwks(self._fetch())
        return True


@dataclass
class WebAuth:
    provider: oidc.Provider
    keys: KeySource
    store: ws.SessionStore
    post: oidc.Post = http_post
    events: Events = field(default=lambda name, data: None)
    clock: Callable[[], int] = field(default=lambda: int(time.time()))
    curation: CurationStore | None = None

    @property
    def origin(self) -> str:
        parts = urlsplit(self.provider.redirect_uri)
        return f"{parts.scheme}://{parts.netloc}"

    def session(self, req: Request) -> ws.Session | None:
        return self.store.get(ws.session_id(req.headers.get("cookie")))

    def authenticated(self, req: Request) -> bool:
        return self.session(req) is not None

    def owns(self, path: str) -> bool:
        return path.startswith(("/auth/", "/v1/curation/")) or path == "/v1/session"

    def dispatch(self, req: Request, path: str, query: str) -> Response:
        routes: dict[str, tuple[str, Callable[[Request, str], Response]]] = {
            "/auth/login": ("GET", self._login),
            "/auth/stepup": ("GET", self._stepup),
            "/auth/callback": ("GET", self._callback),
            "/auth/logout": ("POST", self._logout),
            "/v1/session": ("GET", self._session),
        }
        if self.curation is not None:
            routes["/v1/curation/drafts"] = ("GET", self._drafts)
            routes["/v1/curation/review"] = ("POST", self._review)
        if path not in routes:
            raise ApiError(HTTPStatus.NOT_FOUND, "rota não encontrada")
        method, fn = routes[path]
        if req.method != method:
            raise ApiError(
                HTTPStatus.METHOD_NOT_ALLOWED, "método não permitido", (("Allow", method),)
            )
        if path != "/v1/curation/review" and (req.body_length or req.body):
            raise ApiError(HTTPStatus.BAD_REQUEST, "esta rota não aceita corpo")
        if method == "GET" and path != "/auth/callback" and query:
            raise ApiError(HTTPStatus.BAD_REQUEST, "parâmetros não aceitos nesta rota")
        return fn(req, query)

    # escrita: sessão, mesma origem e CSRF (INV-62)
    def require_write(self, req: Request) -> ws.Session:
        s = self.session(req)
        if s is None:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "sessão ausente ou expirada")
        if req.headers.get("origin") != self.origin:
            raise ApiError(HTTPStatus.FORBIDDEN, "origem não permitida")
        if req.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            raise ApiError(HTTPStatus.FORBIDDEN, "origem não permitida")
        if not ws.csrf_ok(s, req.headers.get(CSRF_HEADER)):
            raise ApiError(HTTPStatus.FORBIDDEN, "token anti-CSRF ausente ou inválido")
        return s

    def _redirect(self, location: str, cookie: str | None = None) -> Response:
        extra = (("Location", location), *((("Set-Cookie", cookie),) if cookie else ()))
        return Response(302, (("Content-Length", "0"), *security_headers(), *extra), b"")

    def _login(self, req: Request, query: str) -> Response:
        p = self.store.begin("login")
        return self._redirect(
            oidc.authorize_url(
                self.provider, state=p.state, nonce=p.nonce, challenge=oidc.challenge(p.verifier)
            )
        )

    def _stepup(self, req: Request, query: str) -> Response:
        s = self.session(req)
        if s is None:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "sessão ausente ou expirada")
        p = self.store.begin("stepup", s.id)
        url = oidc.authorize_url(
            self.provider,
            state=p.state,
            nonce=p.nonce,
            challenge=oidc.challenge(p.verifier),
            stepup=True,
        )
        return self._redirect(url)

    def _fail(self, reason: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST) -> ApiError:
        self.events("auth.failed", {"reason": reason})
        return ApiError(status, "login inválido ou expirado; tente de novo")

    def _verify(self, token: str, nonce: str) -> oidc.Claims:
        def once() -> oidc.Claims:
            return oidc.verify(
                token,
                self.keys.keys(),
                issuer=self.provider.issuer,
                audience=self.provider.client_id,
                nonce=nonce,
                now=self.clock(),
            )

        try:
            return once()
        except oidc.TokenError as exc:
            if "kid" not in str(exc) or not self.keys.refresh():
                raise
            return once()

    def _callback(self, req: Request, query: str) -> Response:
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=bool(query))
        params = dict(pairs)
        names = set(params)
        if (
            len(pairs) != len(params)
            or not _CALLBACK_REQUIRED <= names <= _CALLBACK_REQUIRED | _CALLBACK_OPTIONAL
        ):
            raise ApiError(HTTPStatus.BAD_REQUEST, "parâmetros de retorno inválidos")
        pending = self.store.take(params["state"])
        if pending is None:
            raise self._fail("estado desconhecido, já usado ou expirado")
        if "iss" in params and params["iss"] != self.provider.issuer:  # RFC 9207
            raise self._fail("iss do retorno não confere")
        if "error" in params:
            raise self._fail(f"provedor recusou: {params['error'][:100]}")
        if "code" not in params:
            raise self._fail("retorno sem código")
        try:
            token = oidc.exchange(self.provider, params["code"], pending.verifier, self.post)
            claims = self._verify(token, pending.nonce)
        except (oidc.TokenError, ValueError, OSError) as exc:
            raise self._fail(str(exc)[:200]) from exc
        if pending.purpose == "login":
            old = ws.session_id(req.headers.get("cookie"))
            if old:
                self.store.drop(old)  # sempre um identificador novo (fixação de sessão)
            s = self.store.create(claims)
            self.events("auth.login", {"sub": s.sub})
            return self._redirect(AFTER_LOGIN, ws.set_cookie(s))
        current = self.session(req)
        if current is None or current.id != pending.session_id:
            raise self._fail("step-up concluído fora da sessão que o pediu", HTTPStatus.FORBIDDEN)
        if not self.store.stepup(current, claims):
            raise self._fail("step-up feito por outro usuário", HTTPStatus.FORBIDDEN)
        self.events("auth.stepup", {"sub": current.sub, "acr": claims.acr})
        return self._redirect(AFTER_STEPUP)

    def _logout(self, req: Request, query: str) -> Response:
        s = self.require_write(req)
        self.store.drop(s.id)
        self.events("auth.logout", {"sub": s.sub})
        headers = (("Content-Length", "0"), *security_headers(), ("Set-Cookie", ws.clear_cookie()))
        return Response(204, headers, b"")

    def _json_response(self, data: object) -> Response:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        headers = (("Content-Type", JSON), ("Content-Length", str(len(body))), *security_headers())
        return Response(200, headers, body)

    def _curation(self) -> CurationStore:
        # a rota só existe com curadoria; sem ela, falha fechada (não usa assert: some com -O)
        if self.curation is None:
            raise ApiError(HTTPStatus.NOT_FOUND, "rota inexistente")
        return self.curation

    def _drafts(self, req: Request, query: str) -> Response:
        if self.session(req) is None:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "sessão ausente ou expirada")
        return self._json_response({"drafts": self._curation().drafts()})

    def _review_body(self, req: Request) -> tuple[str, str, list[str]]:
        ctype = req.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            raise ApiError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "corpo deve ser application/json")
        if len(req.body) > MAX_REVIEW_BODY or len(req.body) != req.body_length:
            raise ApiError(HTTPStatus.BAD_REQUEST, "tamanho do corpo inválido")
        try:
            data = json.loads(req.body)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "corpo não é JSON") from exc
        if not isinstance(data, dict) or set(data) != REVIEW_FIELDS:
            raise ApiError(
                HTTPStatus.BAD_REQUEST, "campos esperados: draft, draft_sha256, decisions"
            )
        name, sha, decisions = data["draft"], data["draft_sha256"], data["decisions"]
        if not isinstance(name, str) or not isinstance(sha, str) or not isinstance(decisions, list):
            raise ApiError(HTTPStatus.BAD_REQUEST, "tipos inválidos no corpo")
        if not all(isinstance(d, str) for d in decisions):
            raise ApiError(
                HTTPStatus.BAD_REQUEST, "cada medida exige confirmed, rejected ou skipped"
            )
        return name, sha, decisions

    def _review(self, req: Request, query: str) -> Response:
        """INV-62 (sessão, origem, CSRF), INV-63 (passkey recente; revisor = sub), INV-64."""
        s = self.require_write(req)
        if not self.store.review_ok(s, self.provider.webauthn_acr):
            raise ApiError(HTTPStatus.FORBIDDEN, NEED_STEPUP)
        name, sha, decisions = self._review_body(req)
        try:
            summary = self._curation().review(name, sha, decisions, s.sub)
        except ReviewError as exc:
            raise ApiError(exc.status, exc.detail) from exc
        self.store.consume_stepup(s)
        return self._json_response(summary)

    def _session(self, req: Request, query: str) -> Response:
        s = self.session(req)
        if s is None:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "sessão ausente ou expirada")
        allowed = self.store.review_ok(s, self.provider.webauthn_acr)
        until = (s.stepup_time or 0) + ws.STEPUP_MAX_AGE if allowed else None
        body = json.dumps(
            {"sub": s.sub, "csrf": s.csrf, "review_allowed": allowed, "review_until": until},
            ensure_ascii=False,
        ).encode("utf-8")
        headers = (("Content-Type", JSON), ("Content-Length", str(len(body))), *security_headers())
        return Response(200, headers, body)
