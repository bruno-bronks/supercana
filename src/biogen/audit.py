"""Auditoria somente-anexação com cadeia SHA-256 e redaction (INV-08, T09)."""

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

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


class AuditLog:
    def __init__(self, path: Path, clock: Callable[[], str] = _utc_now) -> None:
        self.path = path
        self.clock = clock
        path.parent.mkdir(parents=True, exist_ok=True)
        self._seq, self._prev = 0, GENESIS
        if path.exists():
            lines = path.read_text(encoding=ENCODING).splitlines()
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
        self._fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        self._fh.flush()  # entrega ao SO a cada evento; fsync fica a critério do deploy
        self._seq += 1
        self._prev = str(record["hash"])
        return self._prev

    @staticmethod
    def verify(path: Path) -> tuple[bool, int | None]:
        """Retorna (ok, índice da primeira linha inválida)."""
        prev = GENESIS
        for i, line in enumerate(path.read_text(encoding=ENCODING).splitlines()):
            try:
                rec = json.loads(line)
                claimed = rec.pop("hash")
            except (json.JSONDecodeError, KeyError):
                return False, i
            if rec.get("seq") != i or rec.get("prev_hash") != prev or _digest(rec) != claimed:
                return False, i
            prev = claimed
        return True, None
