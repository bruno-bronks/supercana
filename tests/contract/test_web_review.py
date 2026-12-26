"""Revisão de curadoria pelo navegador (Sprint 11, etapa 4b; INV-62, INV-63, INV-64; T42, T43).

Mesmo ambiente dos testes da CLI de curadoria (fonte buscada com transporte falso), mais o fluxo
web com provedor OIDC falso.
"""

import contextlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from biogen import web_auth
from biogen import web_session as ws
from biogen.audit import AuditLog
from biogen.catalog import Catalog
from biogen.ingest.raw_store import RawStore
from biogen.inventory import Inventory
from biogen.web_review import CurationStore, ReviewError
from tests.contract.test_cli_curation import DOI, ROW, Fake, env, fake, run  # noqa: F401
from tests.contract.test_web_auth import ORIGIN, Env

pytestmark = pytest.mark.contract
OTHER = {**ROW, "value": 45.3, "trial": "E2", "context_excerpt": ROW["context_excerpt"]}


def store_for(root: Path) -> CurationStore:
    @contextlib.contextmanager
    def ctx() -> Iterator[tuple[Inventory, Catalog, RawStore]]:
        with Inventory(root / "inv.sqlite") as inv, Catalog(root / "c.sqlite") as cat:
            yield inv, cat, RawStore(root / "raw")

    @contextlib.contextmanager
    def audit() -> Iterator[AuditLog]:
        with AuditLog(root / "a.jsonl") as log:
            yield log

    return CurationStore(root / "drafts", ctx, audit)


def write_draft(root: Path, name: str, *rows: dict[str, Any]) -> None:
    d = root / "drafts"
    d.mkdir(exist_ok=True)
    (d / name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


@pytest.fixture
def ready(capsys: pytest.CaptureFixture[str], env: Path, fake: Fake) -> Path:  # noqa: F811
    assert run(capsys, "curation", "fetch", "--doi", DOI)[0] == 0
    return env


def test_drafts_show_cards_only_for_valid_files(ready: Path) -> None:
    write_draft(ready, "bom.jsonl", ROW)
    write_draft(ready, "ruim.jsonl", {**ROW, "value": 99.9})
    (ready / "drafts" / "nome com espaço.jsonl").write_text(json.dumps(ROW), "utf-8")
    (ready / "drafts" / "notas.txt").write_text("x", "utf-8")
    listed = {d["name"]: d for d in store_for(ready).drafts()}
    assert set(listed) == {"bom.jsonl", "ruim.jsonl"}
    assert listed["ruim.jsonl"] == {"name": "ruim.jsonl", "status": "invalid", "problems": 1}
    good = listed["bom.jsonl"]
    assert (good["status"], good["rows"], good["already_recorded"]) == ("valid", 1, 0)
    (c,) = good["pending"]
    assert (c["cultivar"], c["value"], c["excerpt"], c["drafted_by"]) == (
        "RB867515",
        45.3,
        "RB867515 | 45.3",
        "assistant",
    )
    assert c["title"] == "Dry matter of sugarcane cultivars"
    assert c["context"]["trial"] == "E1"


def test_review_records_with_reviewer_and_web_channel(ready: Path) -> None:
    write_draft(ready, "bom.jsonl", ROW)
    s = store_for(ready)
    sha = s.drafts()[0]["draft_sha256"]
    out = s.review("bom.jsonl", sha, ["confirmed"], "user-123")
    assert (out["confirmed"], out["inserted"], out["already_recorded"]) == (1, 1, 0)
    with Inventory(ready / "inv.sqlite") as inv:
        (obs,) = inv.observations()
    assert (obs["reviewer"], obs["verified"]) == ("user-123", True)
    rec = json.loads((ready / "a.jsonl").read_text("utf-8").splitlines()[-1])
    assert rec["event"] == "curation.reviewed"
    assert (rec["data"]["channel"], rec["data"]["reviewer"]) == ("web", "user-123")
    assert s.drafts()[0]["pending"] == []  # já gravada: não aparece de novo


def test_rejected_and_skipped_are_not_recorded(ready: Path) -> None:
    write_draft(ready, "bom.jsonl", ROW)
    s = store_for(ready)
    sha = s.drafts()[0]["draft_sha256"]
    out = s.review("bom.jsonl", sha, ["rejected"], "u")
    assert (out["rejected"], out["inserted"]) == (1, 0)
    out = s.review("bom.jsonl", sha, ["skipped"], "u")
    assert (out["skipped"], out["inserted"]) == (1, 0)
    with Inventory(ready / "inv.sqlite") as inv:
        assert inv.observations() == []


@pytest.mark.parametrize(
    ("name", "sha", "decisions", "status"),
    [("../a.jsonl", None, ["confirmed"], 404), ("nao-existe.jsonl", None, ["confirmed"], 404),
     ("bom.jsonl", "0" * 64, ["confirmed"], 409), ("bom.jsonl", None, [], 409),
     ("bom.jsonl", None, ["confirmed", "confirmed"], 409), ("bom.jsonl", None, ["sim"], 400),
     ("bom.jsonl", None, [None], 400)],
)  # fmt: skip
def test_review_refusals(
    ready: Path, name: str, sha: str | None, decisions: list[Any], status: int
) -> None:
    write_draft(ready, "bom.jsonl", ROW)
    s = store_for(ready)
    real = s.drafts()[0]["draft_sha256"]
    with pytest.raises(ReviewError) as err:
        s.review(name, sha or real, decisions, "u")
    assert err.value.status == status
    with Inventory(ready / "inv.sqlite") as inv:
        assert inv.observations() == []


def test_draft_changed_after_display_is_refused(ready: Path) -> None:
    write_draft(ready, "bom.jsonl", ROW)
    s = store_for(ready)
    sha = s.drafts()[0]["draft_sha256"]
    write_draft(ready, "bom.jsonl", {**ROW, "trial": "E9"})
    with pytest.raises(ReviewError) as err:
        s.review("bom.jsonl", sha, ["confirmed"], "u")
    assert err.value.status == 409


def test_invalid_draft_is_never_recorded_even_with_matching_sha(ready: Path) -> None:
    write_draft(ready, "ruim.jsonl", {**ROW, "value": 99.9})
    import hashlib  # noqa: PLC0415

    sha = hashlib.sha256((ready / "drafts" / "ruim.jsonl").read_bytes()).hexdigest()
    with pytest.raises(ReviewError) as err:
        store_for(ready).review("ruim.jsonl", sha, ["confirmed"], "u")
    assert err.value.status == 409


# --- rotas web ---------------------------------------------------------------


class WebEnv(Env):
    def __init__(self, curation: CurationStore) -> None:
        super().__init__()
        self.web.curation = curation

    def review(self, cookie: str, body: Any, **extra: str) -> Any:
        csrf = self.session(cookie)["csrf"]
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        headers = {"cookie": cookie, "origin": ORIGIN, "x-csrf-token": csrf,
                   "content-type": "application/json"} | extra  # fmt: skip
        from biogen.api import Request, handle  # noqa: PLC0415
        from tests.snapshot_fixture import OPENAPI, SNAP, TOKEN  # noqa: PLC0415

        req = Request("POST", "/v1/curation/review", headers, len(raw), raw)
        return handle(SNAP, TOKEN, req, OPENAPI, web=self.web)


def drafts(w: WebEnv, cookie: str) -> list[dict[str, Any]]:
    r = w.req("GET", "/v1/curation/drafts", {"cookie": cookie})
    assert r.status == 200, r.body
    return list(json.loads(r.body)["drafts"])


def body_for(d: dict[str, Any], decisions: list[str]) -> dict[str, Any]:
    return {"draft": d["name"], "draft_sha256": d["draft_sha256"], "decisions": decisions}


def test_web_review_end_to_end(ready: Path) -> None:
    write_draft(ready, "bom.jsonl", ROW)
    w = WebEnv(store_for(ready))
    assert w.req("GET", "/v1/curation/drafts").status == 401
    cookie = w.login()
    (d,) = drafts(w, cookie)
    r = w.review(cookie, body_for(d, ["confirmed"]))
    assert r.status == 403  # sem passkey recente
    assert "passkey" in json.loads(r.body)["detail"]
    w.stepup(cookie)
    r = w.review(cookie, body_for(d, ["confirmed"]))
    assert r.status == 200, r.body
    assert json.loads(r.body)["inserted"] == 1
    with Inventory(ready / "inv.sqlite") as inv:
        assert inv.observations()[0]["reviewer"] == "user-123"
    # um lote por passkey: o step-up é consumido
    assert w.session(cookie)["review_allowed"] is False
    write_draft(ready, "outro.jsonl", OTHER)
    d2 = next(x for x in drafts(w, cookie) if x["name"] == "outro.jsonl")
    assert w.review(cookie, body_for(d2, ["confirmed"])).status == 403


def test_web_review_needs_csrf_origin_and_json(ready: Path) -> None:
    write_draft(ready, "bom.jsonl", ROW)
    w = WebEnv(store_for(ready))
    cookie = w.login()
    w.stepup(cookie)
    (d,) = drafts(w, cookie)
    good = body_for(d, ["confirmed"])
    assert w.review(cookie, good, **{"x-csrf-token": "errado"}).status == 403
    assert w.review(cookie, good, origin="https://evil.test").status == 403
    assert w.review(cookie, good, **{"content-type": "text/plain"}).status == 415
    assert w.review(cookie, b"{nao json").status == 400
    assert w.review(cookie, [1, 2]).status == 400
    assert w.review(cookie, good | {"reviewer": "outra-pessoa"}).status == 400
    assert w.review(cookie, {"draft": "bom.jsonl"}).status == 400
    with Inventory(ready / "inv.sqlite") as inv:
        assert inv.observations() == []
    assert w.session(cookie)["review_allowed"] is True  # recusas não consomem o step-up


def test_web_review_errors_map_to_http(ready: Path) -> None:
    write_draft(ready, "bom.jsonl", ROW)
    w = WebEnv(store_for(ready))
    cookie = w.login()
    w.stepup(cookie)
    (d,) = drafts(w, cookie)
    assert w.review(cookie, body_for(d, [])).status == 409
    assert w.review(cookie, body_for(d, ["talvez"])).status == 400
    assert w.review(cookie, body_for(d, ["confirmed"]) | {"draft": "../x.jsonl"}).status == 404


def test_without_curation_store_routes_are_404(ready: Path) -> None:
    w = Env()
    cookie = w.login()
    assert w.req("GET", "/v1/curation/drafts", {"cookie": cookie}).status == 404


def test_body_is_refused_on_other_web_routes() -> None:
    w = Env()
    from biogen.api import Request, handle  # noqa: PLC0415
    from tests.snapshot_fixture import OPENAPI, SNAP, TOKEN  # noqa: PLC0415

    r = handle(SNAP, TOKEN, Request("GET", "/auth/login", {}, 3, b"abc"), OPENAPI, web=w.web)
    assert r.status == 400
    assert ws.COOKIE  # módulo de sessão disponível para os testes acima
    assert web_auth.MAX_REVIEW_BODY == 64 * 1024
