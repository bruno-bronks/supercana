"""Instantâneo da Sprint 7: proveniência, métricas de auditoria e hipóteses. Sem rede."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from biogen import identity_links as il
from biogen import kg_store
from biogen import snapshot as snap_mod
from biogen.audit import AuditLog, load_or_create_key
from biogen.catalog import Catalog
from biogen.config import Settings
from biogen.ingest.ena import parse_records
from biogen.inventory import Inventory
from biogen.kg import KnowledgeGraph
from biogen.search import corpus_fingerprint
from biogen.snapshot import (
    PUBLICATION_FIELDS,
    _hypotheses,
    audit_metrics,
    build,
    publications,
)
from tests.integration.test_catalog_exact import SHA, rec
from tests.snapshot_fixture import HYPOTHESIS, ROWS, SNAP, row, snapshot
from tests.unit.test_identity_links import ctx, imported, jsonl, line


def test_publications_keyed_by_reference_with_nulls_normalized() -> None:
    pubs = publications([*ROWS, {**row("W4", "t"), "venue": ""}])
    assert list(pubs) == sorted(pubs)
    assert set(pubs) == {"pub:doi:10.1/a", "pub:pmid:123", "pub:openalex:W3", "pub:openalex:W4"}
    p = pubs["pub:openalex:W4"]
    assert tuple(p) == ("id", *PUBLICATION_FIELDS)
    assert (p["pmid"], p["venue"], p["year"]) == (None, None, 2020)


def test_snapshot_id_changes_with_inputs_only() -> None:
    assert snapshot().snapshot_id == SNAP.snapshot_id
    assert snapshot(rows=ROWS[:2]).snapshot_id != SNAP.snapshot_id
    assert snapshot(graph=False).snapshot_id != SNAP.snapshot_id
    assert len(SNAP.snapshot_id) == 64


def test_audit_metrics_counts_events_and_verifies_chain(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    with AuditLog(path) as log:
        log.append("r", "ingest.run.started", {})
        log.append("r", "llm.call", {"tokens": 1})
        log.append("r", "external_api.call", {})
    m = audit_metrics(path, Settings())
    assert m["audit_events"] == 3
    assert m["audit_events_by_type"] == {
        "external_api.call": 1,
        "ingest.run.started": 1,
        "llm.call": 1,
    }
    assert (m["audit_chain_ok"], m["audit_first_invalid_line"]) == (True, None)
    assert m["paid_llm_events"] == 2
    assert (m["external_api_enabled"], m["external_budget_micro_usd"]) == (False, 0)


def test_audit_metrics_flags_tampering_and_unreadable_lines(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    with AuditLog(path) as log:
        log.append("r", "x", {})
        log.append("r", "y", {})
    lines = path.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[1])
    rec["event"] = "z"
    path.write_text(lines[0] + "\n" + json.dumps(rec) + "\n{quebrado\n", encoding="utf-8")
    m = audit_metrics(path, Settings())
    assert (m["audit_chain_ok"], m["audit_first_invalid_line"]) == (False, 1)
    assert m["audit_events_by_type"] == {"<ilegível>": 1, "x": 1, "z": 1}


def test_audit_metrics_without_file(tmp_path: Path) -> None:
    m = audit_metrics(tmp_path / "nada.jsonl", Settings())
    assert (m["audit_events"], m["audit_chain_ok"], m["paid_llm_events"]) == (0, True, 0)


def test_hypotheses_absent_invalid_and_valid(tmp_path: Path) -> None:
    pubs = {"pub:doi:10.1/a"}
    assert _hypotheses(tmp_path / "x.jsonl", pubs, set())[:2] == ((), "ausente")
    bad = tmp_path / "bad.jsonl"
    bad.write_text("{", encoding="utf-8")
    items, status, _ = _hypotheses(bad, pubs, set())
    assert (items, status) == ((), "inválido: linha 1: JSON inválido")
    good = tmp_path / "good.jsonl"
    good.write_text(json.dumps(HYPOTHESIS, ensure_ascii=False), encoding="utf-8")
    items, status, digest = _hypotheses(good, pubs, set())
    assert (status, items[0]["id"], len(digest)) == ("válido", "H-001", 64)


def test_build_from_empty_local_stores(tmp_path: Path) -> None:
    settings = Settings(
        audit_path=str(tmp_path / "a.jsonl"),
        catalog_path=str(tmp_path / "c.sqlite"),
        kg_path=str(tmp_path / "kg.sqlite"),
        inventory_path=str(tmp_path / "i.sqlite"),
    )
    snap = build(settings, hypotheses_path=tmp_path / "h.jsonl", clock=lambda: "T")
    assert snap.built_at == "T"
    assert snap.graph is None
    assert snap.hypotheses_status == "ausente"
    assert snap.publications == {}
    assert snap.priorities["candidates"] == 0
    assert snap.baseline["decision"]["train"] is False


def test_build_from_populated_local_stores(tmp_path: Path) -> None:
    rows = [{"assembly_accession": "GCA_000000001", "tax_id": "1", "cultivar": "SP80-3280"}]
    ok, _ = parse_records("assembly", json.dumps(rows).encode())
    with Inventory(tmp_path / "i.sqlite") as inv:
        inv.upsert(ok, inv.start_harvest("assembly", "https://x", "a" * 64))
    with Catalog(tmp_path / "c.sqlite") as cat:
        cat.upsert(rec(doi="10.1/a"), cat.start_run("openalex", "q", raw_sha256=SHA))
    kg_store.save(KnowledgeGraph(), tmp_path / "kg.sqlite")
    hyp = {**HYPOTHESIS, "evidence": ["pub:doi:10.1/a", "ena:assembly:GCA_000000001"]}
    (tmp_path / "h.jsonl").write_text(json.dumps(hyp, ensure_ascii=False), encoding="utf-8")
    settings = Settings(
        audit_path=str(tmp_path / "a.jsonl"),
        catalog_path=str(tmp_path / "c.sqlite"),
        kg_path=str(tmp_path / "kg.sqlite"),
        inventory_path=str(tmp_path / "i.sqlite"),
    )
    snap = build(settings, hypotheses_path=tmp_path / "h.jsonl")
    assert snap.hypotheses_status == "válido"
    forged = {**hyp, "evidence": ["ena:sample:GCA_000000001"]}
    (tmp_path / "h.jsonl").write_text(json.dumps(forged, ensure_ascii=False), encoding="utf-8")
    again = build(settings, hypotheses_path=tmp_path / "h.jsonl")
    assert again.hypotheses_status.endswith("evidência inexistente: ena:sample:GCA_000000001")
    assert snap.graph is not None
    assert list(snap.publications) == ["pub:doi:10.1/a"]
    assert snap.report["summary"]
    parsed = datetime.strptime(snap.built_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    assert abs((datetime.now(UTC) - parsed).total_seconds()) < 120


def test_snapshot_id_is_hash_of_named_input_hashes() -> None:
    assert snap_mod._canonical({"b": "é", "a": [1, 2]}) == '{"a":[1,2],"b":"é"}'
    assert snap_mod._sha("é") == hashlib.sha256("é".encode()).hexdigest()
    hyp_sha = _hypotheses(Path("inexistente.jsonl"), set(), set())[2]
    assert hyp_sha == hashlib.sha256(b"").hexdigest()
    snap = snapshot()  # monta dentro do teste (a mutação só vê chamadas feitas em teste)
    graph = snap.graph
    assert graph is not None
    assert snap.priorities["method"]["samples"] == 20
    expected = {
        "inventory": snap.priorities["input_sha256"],
        "baseline": snap.baseline["input_sha256"],
        "catalog": corpus_fingerprint(snap.searcher.docs.values()),
        "graph": snap_mod._sha(graph.export_json()),
        "hypotheses": "h" * 64,
    }
    assert snap.snapshot_id == snap_mod._sha(snap_mod._canonical(expected))


def test_audit_metrics_counts_repeats_and_utf8(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    with AuditLog(path) as log:
        log.append("r", "ação.feita", {})
        log.append("r", "ação.feita", {})
    with path.open("a", encoding="utf-8") as fh:
        fh.write("{x\n{y\n")
    m = audit_metrics(path, Settings())
    assert m["audit_events_by_type"] == {"<ilegível>": 2, "ação.feita": 2}
    assert m["note"] == (
        "Custos vêm só da trilha de auditoria; nenhum evento de chamada paga registrado "
        "significa custo externo zero nas execuções auditadas, não nas demais."
    )


def test_audit_metrics_checks_macs_when_key_exists(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    key = load_or_create_key(tmp_path / "a.key", path)
    with AuditLog(path, key=key) as log:
        log.append("r", "x", {})
    assert audit_metrics(path, Settings())["audit_chain_ok"] is True
    recs = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    recs[0]["mac"] = "0" * 64
    path.write_text(json.dumps(recs[0]) + "\n", encoding="utf-8")
    m = audit_metrics(path, Settings())
    assert (m["audit_chain_ok"], m["audit_first_invalid_line"]) == (False, 0)
    other = tmp_path / "k" / "outra.key"
    load_or_create_key(other, tmp_path / "vazio.jsonl")
    with AuditLog(tmp_path / "b.jsonl", key=load_or_create_key(other, tmp_path / "b.jsonl")) as log:
        log.append("r", "x", {})
    load_or_create_key(tmp_path / "b.key", tmp_path / "vazio.jsonl")  # chave diferente ao lado
    assert audit_metrics(tmp_path / "b.jsonl", Settings(audit_key_path=str(other)))[
        "audit_chain_ok"
    ]  # vale a chave explícita, não a que está ao lado da trilha
    m = audit_metrics(path, Settings(audit_key_path=str(other)))
    assert m["audit_chain_ok"] is False  # chave explícita diferente: MAC não confere
    (tmp_path / "a.key").write_text("{", encoding="utf-8")
    m = audit_metrics(path, Settings())
    assert (m["audit_chain_ok"], m["audit_first_invalid_line"]) == (False, None)


def test_build_feeds_imported_panels_and_links_to_the_gate(tmp_path: Path) -> None:
    """Etapa 2b (INV-82): o instantâneo da API calcula o gate v5 com painéis e vínculos."""
    root, inv_path, p = imported(tmp_path)
    settings = Settings(
        audit_path=str(tmp_path / "a.jsonl"),
        catalog_path=str(tmp_path / "c.sqlite"),
        kg_path=str(tmp_path / "kg.sqlite"),
        inventory_path=str(inv_path),
        markers_dir=str(tmp_path / "markers"),
    )
    before = build(settings, hypotheses_path=tmp_path / "h.jsonl", clock=lambda: "T")
    assert before.baseline["inputs"]["marker_panels"] == 1
    assert before.baseline["inputs"]["identity_links"] == 0
    with Inventory(inv_path) as inv:
        links, problems = il.validate(jsonl(line(p.matrix_sha256)), inv, ctx(root))
        assert problems == []
        il.record(inv, links)
    after = build(settings, hypotheses_path=tmp_path / "h.jsonl", clock=lambda: "T")
    assert after.baseline["inputs"]["identity_links"] == 1
    assert after.baseline["input_sha256"] != before.baseline["input_sha256"]
    assert after.snapshot_id != before.snapshot_id
    assert after.baseline["decision"]["train"] is False
