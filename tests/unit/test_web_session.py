"""Sessões web no servidor, estado de login e CSRF (Sprint 11, etapa 4; INV-62, INV-63, T42)."""

import pytest

from biogen import web_session as ws
from biogen.oidc import Claims

ACR = "passkey"


class Clock:
    def __init__(self) -> None:
        self.t = 1_000_000

    def __call__(self) -> int:
        return self.t


def store() -> tuple[ws.SessionStore, Clock]:
    c = Clock()
    return ws.SessionStore(clock=c), c


def claims(sub: str = "u1", acr: str | None = "1", auth_time: int | None = None) -> Claims:
    return Claims(sub=sub, acr=acr, auth_time=auth_time)


def test_pending_login_is_single_use_and_expires() -> None:
    s, c = store()
    p = s.begin("login")
    assert len(p.state) >= 43
    assert len(p.nonce) >= 43
    assert len(p.verifier) >= 43
    assert s.take(p.state) == p
    assert s.take(p.state) is None  # uso único
    q = s.begin("login")
    c.t += ws.PENDING_TTL + 1
    assert s.take(q.state) is None
    assert s.take("inexistente") is None


def test_pending_is_bounded() -> None:
    s, _ = store()
    first = s.begin("login")
    for _ in range(ws.MAX_PENDING):
        s.begin("login")
    assert s.take(first.state) is None  # o mais antigo saiu


def test_session_ids_and_csrf_are_random_and_long() -> None:
    s, _ = store()
    a, b = s.create(claims()), s.create(claims())
    assert a.id != b.id
    assert a.csrf != b.csrf
    assert len(a.id) >= 43
    assert len(a.csrf) >= 43


def test_idle_and_absolute_expiry() -> None:
    s, c = store()
    sess = s.create(claims())
    c.t += ws.IDLE - 1
    assert s.get(sess.id) is sess
    c.t += ws.IDLE - 1
    assert s.get(sess.id) is sess  # uso renova o ocioso
    c.t += ws.IDLE + 1
    assert s.get(sess.id) is None
    sess = s.create(claims())
    for _ in range(ws.ABSOLUTE // (ws.IDLE - 10) + 2):
        c.t += ws.IDLE - 10
        s.get(sess.id)
    assert s.get(sess.id) is None


def test_sessions_are_bounded() -> None:
    s, c = store()
    first = s.create(claims())
    for _ in range(ws.MAX_SESSIONS):
        c.t += 1
        s.create(claims())
    assert s.get(first.id) is None


def test_drop() -> None:
    s, _ = store()
    sess = s.create(claims())
    s.drop(sess.id)
    assert s.get(sess.id) is None
    s.drop("inexistente")


def test_csrf_check() -> None:
    s, _ = store()
    sess = s.create(claims())
    assert ws.csrf_ok(sess, sess.csrf)
    for bad in (None, "", sess.csrf + "x", sess.csrf.upper(), " " + sess.csrf):
        assert not ws.csrf_ok(sess, bad)


def test_review_needs_recent_passkey() -> None:
    s, c = store()
    sess = s.create(claims(acr="1", auth_time=c.t))
    assert not s.review_ok(sess, ACR)  # login comum não basta
    assert s.stepup(sess, claims(acr=ACR, auth_time=c.t))
    assert s.review_ok(sess, ACR)
    c.t += ws.STEPUP_MAX_AGE
    assert s.review_ok(sess, ACR)
    c.t += 1
    assert not s.review_ok(sess, ACR)  # mais de 5 minutos


def test_stepup_requires_same_user_and_acr_and_time() -> None:
    s, c = store()
    sess = s.create(claims(sub="u1"))
    assert not s.stepup(sess, claims(sub="u2", acr=ACR, auth_time=c.t))
    assert not s.review_ok(sess, ACR)
    assert s.stepup(sess, claims(sub="u1", acr=ACR, auth_time=None))
    assert not s.review_ok(sess, ACR)  # sem auth_time
    assert s.stepup(sess, claims(sub="u1", acr=ACR, auth_time=c.t + 3600))
    assert not s.review_ok(sess, ACR)  # auth_time no futuro


def test_stepup_rotates_csrf() -> None:
    s, c = store()
    sess = s.create(claims())
    old = sess.csrf
    s.stepup(sess, claims(acr=ACR, auth_time=c.t))
    assert sess.csrf != old


def test_cookie_attributes() -> None:
    s, _ = store()
    sess = s.create(claims())
    cookie = ws.set_cookie(sess)
    assert cookie.startswith(f"{ws.COOKIE}={sess.id};")
    for attr in ("Path=/", "HttpOnly", "Secure", "SameSite=Strict", f"Max-Age={ws.ABSOLUTE}"):
        assert attr in cookie
    assert "Domain" not in cookie
    assert (
        ws.clear_cookie() == f"{ws.COOKIE}=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0"
    )


SID = "A" * 43


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, None),
        ("", None),
        (f"{ws.COOKIE}={SID}", SID),
        (f"outro=1; {ws.COOKIE}={SID}; x=2", SID),
        (f"{ws.COOKIE}={SID}; {ws.COOKIE}={SID}B", None),  # cookie duplicado: ambíguo, recusa
        (f"biogen_session={SID}", None),
        (f"{ws.COOKIE}=abc", None),  # curto demais para um identificador real
        (f"{ws.COOKIE}=" + "a" * 200, None),
        (f"{ws.COOKIE}=a b", None),
    ],
)
def test_session_id_from_cookie(header: str | None, expected: str | None) -> None:
    assert ws.session_id(header) == expected
