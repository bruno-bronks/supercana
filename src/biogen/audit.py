"""Auditoria somente-anexação com cadeia SHA-256, HMAC, âncora e redaction.

INV-08, T09 (Sprint 0); INV-48, INV-49, T09b (Sprint 8, ADR-0017).
"""

import hashlib
import hmac
import json
import os
import re
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from biogen.jsonl import lines as jsonl_lines

REDACTED = "[REDACTED]"
_SENSITIVE_KEYS = re.compile(
    r"pass(word)?|secret|api[_-]?key|authorization|cookie|credential|private[_-]?key"
    r"|(^|[_-])token$",  # "access_token" sim; "input_tokens" (contagem) não
    re.I,
)
_SECRET_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]+", re.I),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
]
GENESIS = "0" * 64
ENCODING = "utf-8"  # pragma: no mutate  (variação de caixa é equivalente)


def redact(value: object) -> object:
    if isinstance(value, dict):
        return {
            k: REDACTED if _SENSITIVE_KEYS.search(str(k)) else redact(v) for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(v) for v in value]
    if isinstance(value, str):
        for pat in _SECRET_PATTERNS:
            value = pat.sub(REDACTED, value)
        return value
    return value


def _digest(record: dict[str, object]) -> str:
    body = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(body.encode(ENCODING)).hexdigest()


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


KEY_VERSION = 1
ANCHOR_VERSION = 1
KEY_BYTES = 32
_HEX64 = re.compile(r"[0-9a-f]{64}")


class AuditKeyError(ValueError):
    """Chave ausente ou malformada; a mensagem nunca traz o conteúdo da chave."""


@dataclass(frozen=True, slots=True)
class AuditKey:
    key: bytes = field(repr=False)
    first_seq: int


def mac(key: AuditKey, message: str) -> str:
    return hmac.new(key.key, message.encode(ENCODING), hashlib.sha256).hexdigest()


def _parse_key(text: str) -> AuditKey:
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        doc = None
    ok = (
        isinstance(doc, dict)
        and doc.get("version") == KEY_VERSION
        and isinstance(doc.get("key"), str)
        and _HEX64.fullmatch(doc["key"]) is not None
        and type(doc.get("first_seq")) is int
        and doc["first_seq"] >= 0
    )
    if not ok:
        raise AuditKeyError("chave de auditoria inválida")
    return AuditKey(bytes.fromhex(doc["key"]), doc["first_seq"])


def load_key(path: Path) -> AuditKey:
    if not path.exists():
        raise AuditKeyError(f"chave de auditoria ausente: {path}")
    return _parse_key(path.read_text(encoding=ENCODING))


def _count_events(log_path: Path) -> int:
    if not log_path.exists():
        return 0
    return len(jsonl_lines(log_path.read_text(encoding=ENCODING)))


def load_or_create_key(key_path: Path, log_path: Path) -> AuditKey:
    """Cria a chave uma única vez; `first_seq` = eventos já existentes (legados)."""
    if key_path.exists():
        return load_key(key_path)
    key = AuditKey(secrets.token_bytes(KEY_BYTES), _count_events(log_path))
    doc = {"version": KEY_VERSION, "key": key.key.hex(), "first_seq": key.first_seq}
    key_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding=ENCODING) as fh:
        fh.write(json.dumps(doc))
    return key


class AuditLog:
    def __init__(
        self, path: Path, clock: Callable[[], str] = _utc_now, key: AuditKey | None = None
    ) -> None:
        self.path = path
        self.clock = clock
        self.key = key
        path.parent.mkdir(parents=True, exist_ok=True)
        self._seq, self._prev = 0, GENESIS
        if path.exists():
            lines = jsonl_lines(path.read_text(encoding=ENCODING))
            if lines:
                last = json.loads(lines[-1])
                self._seq, self._prev = int(last["seq"]) + 1, str(last["hash"])
        # Mantido aberto: abrir/fechar por evento custava ~13 ms no Windows (medido).
        self._fh = path.open("a", encoding=ENCODING, newline="\n")  # LF em qualquer SO

    def close(self) -> None:
        self._fh.close()

    def __enter__(self) -> "AuditLog":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def append(self, run_id: str, event: str, data: Mapping[str, object]) -> str:
        record: dict[str, object] = {
            "seq": self._seq,
            "ts": self.clock(),
            "run_id": run_id,
            "event": event,
            "data": redact(dict(data)),
            "prev_hash": self._prev,
        }
        record["hash"] = _digest(record)
        if self.key is not None and self._seq >= self.key.first_seq:
            record["mac"] = mac(self.key, str(record["hash"]))
        self._fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        self._fh.flush()  # entrega ao SO a cada evento; fsync fica a critério do deploy
        self._seq += 1
        self._prev = str(record["hash"])
        return self._prev

    @staticmethod
    def verify(path: Path) -> tuple[bool, int | None]:
        """Retorna (ok, índice da primeira linha inválida)."""
        prev = GENESIS
        for i, line in enumerate(jsonl_lines(path.read_text(encoding=ENCODING))):
            try:
                rec = json.loads(line)
                claimed = rec.pop("hash")
            except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
                return False, i
            rec.pop("mac", None)
            if rec.get("seq") != i or rec.get("prev_hash") != prev or _digest(rec) != claimed:
                return False, i
            prev = claimed
        return True, None


@dataclass(frozen=True, slots=True)
class Verification:
    ok: bool
    first_invalid: int | None
    events: int
    legacy: int
    reason: str | None


def _records(path: Path) -> list[str]:
    return jsonl_lines(path.read_text(encoding=ENCODING)) if path.exists() else []


Problem = tuple[int | None, str]


def _mac_problem(recs: list[dict[str, Any]], key: AuditKey) -> Problem | None:
    for i in range(key.first_seq, len(recs)):
        got = recs[i].get("mac")
        if got is None:
            return i, "MAC ausente"
        if not isinstance(got, str) or not hmac.compare_digest(got, mac(key, recs[i]["hash"])):
            return i, "MAC inválido"
    return None


def _anchor_problem(
    recs: list[dict[str, Any]], key: AuditKey | None, anchor: Mapping[str, Any]
) -> Problem | None:
    if key is None:
        return None, "âncora exige a chave"
    count, last, tag = anchor.get("count"), anchor.get("last_hash"), anchor.get("mac")
    if not (
        anchor.get("version") == ANCHOR_VERSION
        and isinstance(count, int)
        and not isinstance(count, bool)
        and count >= 0
        and isinstance(last, str)
        and isinstance(tag, str)
        and hmac.compare_digest(tag, mac(key, f"{count}:{last}"))
    ):
        return None, "âncora inválida"
    if count > len(recs):
        return len(recs), "trilha mais curta que a âncora"
    actual = recs[count - 1]["hash"] if count else GENESIS
    if actual != last:
        return count - 1, "âncora não confere"
    return None


def check(
    path: Path, key: AuditKey | None = None, anchor: Mapping[str, Any] | None = None
) -> Verification:
    """Cadeia; com chave, MAC desde `first_seq` (INV-48); com âncora, prefixo fixo (INV-49)."""
    lines = _records(path)
    n = len(lines)
    legacy = min(key.first_seq, n) if key is not None else 0
    ok, bad = AuditLog.verify(path) if lines else (True, None)
    problem: Problem | None = None if ok else (bad, "cadeia quebrada")
    recs = [json.loads(x) for x in lines] if problem is None else []
    if problem is None and key is not None:
        problem = _mac_problem(recs, key)
    if problem is None and anchor is not None:
        problem = _anchor_problem(recs, key, anchor)
    if problem is not None:
        return Verification(False, problem[0], n, legacy, problem[1])
    return Verification(True, None, n, legacy, None)


def make_anchor(path: Path, key: AuditKey, created_at: str) -> dict[str, Any]:
    lines = _records(path)
    last = json.loads(lines[-1])["hash"] if lines else GENESIS
    count = len(lines)
    return {
        "version": ANCHOR_VERSION,
        "count": count,
        "last_hash": last,
        "mac": mac(key, f"{count}:{last}"),
        "created_at": created_at,
    }
