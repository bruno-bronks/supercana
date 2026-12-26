"""Sessões web no servidor, estado de login pendente e CSRF (Sprint 11, etapa 4; ADR-0022).

INV-62 e INV-63; ameaças T42 e T43. Tudo em memória: reiniciar o servidor encerra as sessões. O
navegador só recebe o identificador opaco num cookie `__Host-` (HttpOnly, Secure,
SameSite=Strict); o token de identidade nunca vai para o JavaScript.
"""

import hmac
import re
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from biogen.oidc import Claims, new_verifier

COOKIE = "__Host-biogen_session"
IDLE = 30 * 60  # segundos sem uso
ABSOLUTE = 8 * 3600  # duração máxima de uma sessão
PENDING_TTL = 10 * 60  # login iniciado e não concluído
STEPUP_MAX_AGE = 5 * 60  # passkey vale para revisar por 5 minutos (ADR-0022, item 3)
CLOCK_SKEW = 60
MAX_SESSIONS = 100
MAX_PENDING = 100
_ID = re.compile(r"[A-Za-z0-9_-]{43,128}")
Purpose = Literal["login", "stepup"]


def _token() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


@dataclass(frozen=True, slots=True)
class Pending:
    state: str
    nonce: str
    verifier: str
    purpose: Purpose
    session_id: str | None
    created: int


@dataclass(slots=True)
class Session:
    id: str
    csrf: str
    sub: str
    acr: str | None
    auth_time: int | None
    created: int
    last_seen: int
    stepup_acr: str | None = field(default=None)
    stepup_time: int | None = field(default=None)


class SessionStore:
    def __init__(self, clock: Callable[[], int] = lambda: int(time.time())) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._pending: OrderedDict[str, Pending] = OrderedDict()

    def begin(self, purpose: Purpose, session_id: str | None = None) -> Pending:
        p = Pending(_token(), _token(), new_verifier(), purpose, session_id, self._clock())
        with self._lock:
            self._pending[p.state] = p
            while len(self._pending) > MAX_PENDING:
                self._pending.popitem(last=False)
        return p

    def take(self, state: str) -> Pending | None:
        """Estado de uso único; expirado ou desconhecido devolve None."""
        with self._lock:
            p = self._pending.pop(state, None)
        if p is None or self._clock() - p.created > PENDING_TTL:
            return None
        return p

    def create(self, claims: Claims) -> Session:
        now = self._clock()
        s = Session(_token(), _token(), claims.sub, claims.acr, claims.auth_time, now, now)
        with self._lock:
            self._sessions[s.id] = s
            while len(self._sessions) > MAX_SESSIONS:
                self._sessions.popitem(last=False)
        return s

    def get(self, session_id: str | None) -> Session | None:
        if not session_id:
            return None
        now = self._clock()
        with self._lock:
            s = self._sessions.get(session_id)
            if s is None:
                return None
            if now - s.last_seen > IDLE or now - s.created > ABSOLUTE:
                del self._sessions[session_id]
                return None
            s.last_seen = now
            return s

    def drop(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def stepup(self, s: Session, claims: Claims) -> bool:
        """Registra a reautenticação; recusa se o usuário mudou. Troca o token anti-CSRF."""
        if claims.sub != s.sub:
            return False
        with self._lock:
            s.stepup_acr = claims.acr
            s.stepup_time = claims.auth_time
            s.csrf = _token()
        return True

    def consume_stepup(self, s: Session) -> None:
        """Um lote por passkey (ADR-0022, item 3): depois de gravar, exige novo step-up."""
        with self._lock:
            s.stepup_acr = None
            s.stepup_time = None
            s.csrf = _token()

    def review_ok(self, s: Session, webauthn_acr: str) -> bool:
        """INV-63: `acr` de passkey e `auth_time` de no máximo 5 minutos (e não no futuro)."""
        t = s.stepup_time
        now = self._clock()
        return (
            s.stepup_acr == webauthn_acr
            and t is not None
            and t <= now + CLOCK_SKEW
            and now - t <= STEPUP_MAX_AGE
        )


def csrf_ok(s: Session, header: str | None) -> bool:
    return bool(header) and hmac.compare_digest(str(header).encode(), s.csrf.encode())


def set_cookie(s: Session) -> str:
    return f"{COOKIE}={s.id}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age={ABSOLUTE}"


def clear_cookie() -> str:
    return f"{COOKIE}=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0"


def session_id(header: str | None) -> str | None:
    """Identificador do cookie da sessão; ausente, malformado ou repetido devolve None."""
    if not header:
        return None
    found = []
    for part in header.split(";"):
        name, sep, value = part.strip().partition("=")
        if sep and name == COOKIE:
            found.append(value)
    if len(found) != 1 or not _ID.fullmatch(found[0]):
        return None
    return found[0]
