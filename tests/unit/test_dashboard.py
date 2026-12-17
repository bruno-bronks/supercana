"""INV-46 — dashboard estático. Instantâneo sintético; não é evidência."""

import base64
import hashlib
import re
from pathlib import Path

from biogen import dashboard
from tests.snapshot_fixture import SNAP, cultivar, report, snapshot

GOLDEN = Path(__file__).parent.parent / "fixtures" / "dashboard_golden.html"


def test_golden() -> None:
    assert dashboard.render(SNAP) == GOLDEN.read_text(encoding="utf-8")


def test_csp_hash_matches_the_embedded_style() -> None:
    html = dashboard.render(SNAP)
    style = re.search(r"<style>(.*?)</style>", html, re.S)
    assert style is not None
    digest = base64.b64encode(hashlib.sha256(style.group(1).encode()).digest()).decode()
    assert f"style-src 'sha256-{digest}'" in html
    assert dashboard.csp() == (
        f"default-src 'none'; style-src 'sha256-{digest}'; img-src 'none'; "
        "base-uri 'none'; form-action 'none'"
    )


def test_covers_every_rf07_section() -> None:
    html = dashboard.render(SNAP)
    for title in ("Busca", "Grafo", "Evidências e hipóteses", "Lacunas", "Custos e auditoria"):
        assert f"<h2>{title}</h2>" in html


def test_without_graph_explains_how_to_build_it() -> None:
    html = dashboard.render(snapshot(graph=False))
    assert "Grafo não construído (<code>biogen kg build</code>)." in html


def test_long_gap_list_is_truncated() -> None:
    extra = {f"C{i:03d}": cultivar() for i in range(45)}
    html = dashboard.render(snapshot(rep=report(extra)))
    assert "Cultivares com genótipo (metadado) e sem fenótipo: 48." in html
    assert "C038, C039 …</p>" in html  # 40 primeiras (C000–C039), depois reticências
    assert "C040" not in html.split("Primeiras:")[1].split("</p>")[0]


def test_broken_audit_chain_is_flagged() -> None:
    snap = snapshot()
    object.__setattr__(snap, "metrics", {**snap.metrics, "audit_chain_ok": False})
    assert "<b>VIOLADA</b>cadeia de auditoria" in dashboard.render(snap)
