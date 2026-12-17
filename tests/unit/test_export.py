"""INV-47 — envelope de exportação v1. Instantâneo sintético; não é evidência."""

import hashlib
import json

from biogen import export
from biogen.export import ENVELOPE_FIELDS, PAYLOAD_FIELDS, canonical, envelope, payload, verify
from tests.snapshot_fixture import SNAP, snapshot


def test_envelope_fields_and_hashes() -> None:
    env = envelope(SNAP, occurred_at="2026-12-16T00:00:00Z")
    assert tuple(env) == ENVELOPE_FIELDS
    assert env["schema_version"] == "1"
    assert env["event_type"] == "supercana.snapshot.exported"
    assert env["producer"] == "biogen"
    assert env["run_id"] == f"export-{SNAP.snapshot_id[:12]}"
    assert env["occurred_at"] == "2026-12-16T00:00:00Z"
    body = canonical(env["payload"]).encode()
    assert env["payload_sha256"] == hashlib.sha256(body).hexdigest()
    event = f"supercana.snapshot.exported\x1f{SNAP.snapshot_id}\x1f2026-12-16T00:00:00Z"
    assert env["event_id"] == hashlib.sha256(event.encode()).hexdigest()


def test_canonical_form_is_sorted_compact_utf8() -> None:
    assert canonical({"b": "ç", "a": [1, 2]}) == '{"a":[1,2],"b":"ç"}'


def test_payload_is_minimal_allowlist() -> None:
    p = payload(SNAP)
    assert tuple(p) == PAYLOAD_FIELDS
    assert p["cultivars"][0] == {
        "key": "Q240",
        "genotype": False,
        "expression": False,
        "literature": 0,
        "observations": 0,
    }
    assert [c["key"] for c in p["cultivars"]] == ["Q240", "R570", "RB867515", "SP803280"]
    assert p["hypotheses"] == [
        {
            "id": "H-001",
            "class": "documentado",
            "status": "proposed",
            "reviewer": "none",
            "statement": "Teste <b>sintético</b> & enunciado",
            "evidence": ["pub:doi:10.1/a"],
        }
    ]
    assert p["priorities"]["stable_top"] == list(SNAP.priorities["stable_top"])
    assert p["baseline"] == {
        "input_sha256": SNAP.baseline["input_sha256"],
        "train": False,
        "outcome": "não treinar",
    }
    assert len(p["caveats"]) == 3


def test_deterministic_for_same_snapshot_and_clock() -> None:
    a = envelope(snapshot(), occurred_at="t")
    b = envelope(snapshot(), occurred_at="t")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert envelope(snapshot(), occurred_at="u")["event_id"] != a["event_id"]
    assert envelope(snapshot(), occurred_at="u")["payload_sha256"] == a["payload_sha256"]


def test_verify_rejects_reordered_or_missing_fields() -> None:
    env = envelope(SNAP, occurred_at="t")
    assert verify(env)
    reordered = dict(reversed(list(env.items())))
    assert not verify(reordered)
    missing = {k: v for k, v in env.items() if k != "producer"}
    assert not verify(missing)
    bad_payload = {**env, "payload": "x"}
    assert not verify(bad_payload)
    assert export.SCHEMA_VERSION == "1"
