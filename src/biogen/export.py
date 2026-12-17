"""Envelope de exportação v1 para integração futura (Sprint 7; INV-47; ADR-0016).

Gera, a partir do instantâneo, um envelope versionado com payload mínimo e hash. Não há
transporte neste módulo: gravar o arquivo é o limite. O destino (AgroShield ou outro) não
está descrito no repositório; nenhum formato dele é presumido.
"""

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from biogen.snapshot import Snapshot

SCHEMA_VERSION = "1"
EVENT_TYPE = "supercana.snapshot.exported"
PRODUCER = "biogen"
ENVELOPE_FIELDS = (
    "schema_version",
    "event_id",
    "event_type",
    "producer",
    "run_id",
    "occurred_at",
    "payload_sha256",
    "payload",
)
PAYLOAD_FIELDS = ("snapshot_id", "cultivars", "hypotheses", "priorities", "baseline", "caveats")
CULTIVAR_FIELDS = ("key", "genotype", "expression", "literature", "observations")
HYPOTHESIS_FIELDS = ("id", "class", "status", "reviewer", "statement", "evidence")


def canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def payload(snap: Snapshot) -> dict[str, Any]:
    """Só campos da lista permitida: resumo agregado, sem brutos nem textos de terceiros."""
    cultivars = snap.report["cultivars"]
    pri = snap.priorities
    dec = snap.baseline["decision"]
    return {
        "snapshot_id": snap.snapshot_id,
        "cultivars": [
            {
                "key": k,
                "genotype": cultivars[k]["genotype"],
                "expression": cultivars[k]["expression"],
                "literature": len(cultivars[k]["literature"]),
                "observations": len(cultivars[k]["observations"]),
            }
            for k in sorted(cultivars)
        ],
        "hypotheses": [{f: h[f] for f in HYPOTHESIS_FIELDS} for h in snap.hypotheses],
        "priorities": {
            "input_sha256": pri["input_sha256"],
            "stable_top": list(pri["stable_top"]),
            "method": dict(pri["method"]),
        },
        "baseline": {
            "input_sha256": snap.baseline["input_sha256"],
            "train": dec["train"],
            "outcome": dec["outcome"],
        },
        "caveats": [
            "Genótipo = metadado ENA (sequência depositada), não genótipo chamado.",
            "Prioridade de curadoria, não previsão de fenótipo.",
            "Hipóteses sem revisor humano não são aceitas.",
        ],
    }


def envelope(snap: Snapshot, *, occurred_at: str) -> dict[str, Any]:
    body = payload(snap)
    body_sha = _sha(canonical(body))
    event_id = _sha(f"{EVENT_TYPE}\x1f{snap.snapshot_id}\x1f{occurred_at}")
    return {
        "schema_version": SCHEMA_VERSION,
        "event_id": event_id,
        "event_type": EVENT_TYPE,
        "producer": PRODUCER,
        "run_id": f"export-{snap.snapshot_id[:12]}",
        "occurred_at": occurred_at,
        "payload_sha256": body_sha,
        "payload": body,
    }


def verify(env: Mapping[str, Any]) -> bool:
    """O consumidor confere: versão conhecida, campos exatos e hash do payload."""
    return (
        tuple(env) == ENVELOPE_FIELDS
        and env["schema_version"] == SCHEMA_VERSION
        and isinstance(env["payload"], Mapping)
        and tuple(env["payload"]) == PAYLOAD_FIELDS
        and _sha(canonical(env["payload"])) == env["payload_sha256"]
    )
