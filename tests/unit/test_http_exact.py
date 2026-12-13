"""Saídas exatas do cliente HTTP: requisição preparada, ritmo, redirects e conexão fixada."""

import ssl

import pytest

from biogen.ingest.http import (
    USER_AGENT,
    HttpError,
    HttpLimits,
    HttpResponse,
    PreparedRequest,
    SafeHttpClient,
    Timing,
    _PinnedHTTPSConnection,
)

HOST = "api.openalex.org"
IP = "104.20.0.10"


class Rec:
    def __init__(self, responses: list[HttpResponse]) -> None:
        self.responses = responses
        self.reqs: list[PreparedRequest] = []

    def request(self, req: PreparedRequest) -> HttpResponse:
        self.reqs.append(req)
        return self.responses.pop(0)


class Clock:
    def __init__(self, times: list[float]) -> None:
        self.times = times

    def __call__(self) -> float:
        return self.times.pop(0)


def make(
    t: Rec, limits: HttpLimits, clock: Clock | None = None
) -> tuple[SafeHttpClient, list[float]]:
    slept: list[float] = []
    timing = Timing(sleep=slept.append, clock=clock or (lambda: 0.0))
    c = SafeHttpClient(
        frozenset({HOST}), transport=t, resolver=lambda _h: [IP], timing=timing, limits=limits
    )
    return c, slept


def test_prepared_request_exact() -> None:
    t = Rec([HttpResponse(200, {}, b"{}"), HttpResponse(200, {}, b"{}")])
    lim = HttpLimits(timeout=7.5, max_bytes=1234, min_interval=0)
    c, _ = make(t, lim)
    c.get(f"https://{HOST}/works?search=x&per-page=5")
    c.get(f"https://{HOST}")
    first, second = t.reqs
    assert first == PreparedRequest(
        IP,
        HOST,
        "/works?search=x&per-page=5",
        {"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Encoding": "identity"},
        7.5,
        1234,
    )
    assert second.target == "/"
    assert dict(first.headers) == dict(second.headers)
    assert list(first.headers) == ["User-Agent", "Accept", "Accept-Encoding"]


def test_body_at_exact_limit_is_accepted() -> None:
    t = Rec([HttpResponse(200, {}, b"x" * 10), HttpResponse(200, {}, b"x" * 11)])
    c, _ = make(t, HttpLimits(max_bytes=10, min_interval=0))
    assert c.get(f"https://{HOST}/a").body == b"x" * 10
    with pytest.raises(HttpError, match=r"^resposta excede o tamanho máximo \(10 bytes\)$"):
        c.get(f"https://{HOST}/a")


def test_pace_sleeps_exactly_the_remaining_interval() -> None:
    # clock: 1ª chamada marca _last=10; 2ª lê 10.25 (passaram 0.25 de 1.0) e depois marca.
    t = Rec([HttpResponse(200, {}, b""), HttpResponse(200, {}, b"")])
    c, slept = make(t, HttpLimits(min_interval=1.0), Clock([10.0, 10.25, 11.0]))
    c.get(f"https://{HOST}/a")
    c.get(f"https://{HOST}/a")
    assert slept == [0.75]


def test_pace_no_sleep_when_interval_already_elapsed_exactly() -> None:
    t = Rec([HttpResponse(200, {}, b""), HttpResponse(200, {}, b"")])
    c, slept = make(t, HttpLimits(min_interval=1.0), Clock([10.0, 11.0, 11.0]))
    c.get(f"https://{HOST}/a")
    c.get(f"https://{HOST}/a")
    assert slept == []


def test_pace_disabled_with_zero_interval() -> None:
    t = Rec([HttpResponse(200, {}, b""), HttpResponse(200, {}, b"")])
    c, slept = make(t, HttpLimits(min_interval=0), Clock([10.0, 5.0, 5.0]))
    c.get(f"https://{HOST}/a")
    c.get(f"https://{HOST}/a")
    assert slept == []


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_every_redirect_status_is_followed(status: int) -> None:
    t = Rec([HttpResponse(status, {"location": "/b"}, b""), HttpResponse(200, {}, b"ok")])
    c, _ = make(t, HttpLimits(min_interval=0))
    assert c.get(f"https://{HOST}/a").body == b"ok"
    assert [r.target for r in t.reqs] == ["/a", "/b"]


@pytest.mark.parametrize("status", [300, 304, 309])
def test_non_redirect_3xx_is_an_error(status: int) -> None:
    t = Rec([HttpResponse(status, {"location": "/b"}, b"")])
    c, _ = make(t, HttpLimits(min_interval=0))
    with pytest.raises(HttpError, match=rf"^HTTP {status} em /a$"):
        c.get(f"https://{HOST}/a?q=1")
    assert len(t.reqs) == 1


def test_redirect_without_location_stays_on_same_url_until_limit() -> None:
    t = Rec([HttpResponse(302, {}, b"") for _ in range(3)])
    c, _ = make(t, HttpLimits(min_interval=0, max_redirects=2))
    with pytest.raises(HttpError, match=r"^excesso de redirecionamentos$"):
        c.get(f"https://{HOST}/a")
    assert [r.target for r in t.reqs] == ["/a", "/a", "/a"]


def test_pinned_connection_targets_443_with_given_context() -> None:
    ctx = ssl.create_default_context()
    conn = _PinnedHTTPSConnection(HOST, IP, 3.0, ctx)
    assert (conn.host, conn.port, conn.timeout) == (HOST, 443, 3.0)
    assert vars(conn)["_context"] is ctx  # contexto do chamador, não o padrão do http.client
    assert conn._pinned_ip == IP
