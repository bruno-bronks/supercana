"""REQ: RNF06 — trilha de auditoria somente-anexação com cadeia de hash (INV-08)."""

import hashlib
import json
from pathlib import Path

import pytest

from biogen.audit import AuditLog, _digest, _utc_now, redact


def clock() -> str:
    return "2026-12-10T00:00:00Z"


def test_append_and_verify(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl", clock=clock)
    log.append("run-1", "research.run.started", {"query": "fibra"})
    log.append("run-1", "research.run.completed", {"tokens": 12})
    log.close()
    assert AuditLog.verify(tmp_path / "audit.jsonl") == (True, None)


def test_chain_resumes_after_reopen(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    with AuditLog(path, clock=clock) as _log:
        _log.append("r", "a", {})
    with AuditLog(path, clock=clock) as _log:
        _log.append("r", "b", {})
    lines = path.read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[1])["seq"] == 1
    assert AuditLog.verify(path) == (True, None)


def test_redaction_of_secrets() -> None:
    data = {
        "api_key": "abc",
        "nested": {"Authorization": "Bearer eyJhbGciOi.xxx.yyy"},
        "msg": "token sk-ant-api03-AAAAAAAAAAAAAAAAAAAA and AKIAABCDEFGHIJKLMNOP",
        "items": ["ghp_0123456789abcdefghijklmnopqrstuvwxyzAB"],
        "ok": "biomassa 42 t/ha",
        "access_token": "tok123",
        "input_tokens": 42,
    }
    out = redact(data)
    assert isinstance(out, dict)
    dumped = json.dumps(out)
    for secret in ("abc", "eyJhbGciOi", "sk-ant-api03", "AKIAABCDEFGHIJKLMNOP", "ghp_0123"):
        assert secret not in dumped
    assert out["ok"] == "biomassa 42 t/ha"
    assert out["access_token"] == "[REDACTED]"
    assert out["input_tokens"] == 42


@pytest.mark.adversarial
def test_tampering_detected(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path, clock=clock)
    for i in range(3):
        log.append("r", "e", {"i": i})
    log.close()
    lines = path.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[1])
    rec["data"]["i"] = 99
    lines[1] = json.dumps(rec)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert AuditLog.verify(path) == (False, 1)


@pytest.mark.adversarial
def test_deletion_detected(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path, clock=clock)
    for i in range(3):
        log.append("r", "e", {"i": i})
    log.close()
    lines = path.read_text(encoding="utf-8").splitlines()
    del lines[1]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, bad = AuditLog.verify(path)
    assert not ok
    assert bad == 1


@pytest.mark.adversarial
def test_secret_never_written_to_disk(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    secret_data: dict[str, object] = {"password": "s3cr3t", "x": "sk-ant-zzzzzzzzzzzzzzzzzz"}
    with AuditLog(path, clock=clock) as _log:
        _log.append("r", "e", secret_data)
    raw = path.read_text(encoding="utf-8")
    assert "s3cr3t" not in raw
    assert "sk-ant-zzzz" not in raw


@pytest.mark.adversarial
def test_malformed_line_detected(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    with AuditLog(path, clock=clock) as _log:
        _log.append("r", "e", {})
    with path.open("a", encoding="utf-8") as fh:
        fh.write("{nao-json\n")
    assert AuditLog.verify(path) == (False, 1)


@pytest.mark.adversarial
def test_known_limitation_tail_truncation_not_detected(tmp_path: Path) -> None:
    """LIMITAÇÃO CONHECIDA (threat-model T09b): sem âncora externa do último hash,
    remover registros do FINAL não é detectável. Se este teste falhar, a mitigação
    foi implementada: atualize o threat model e inverta o assert."""
    path = tmp_path / "audit.jsonl"
    with AuditLog(path, clock=clock) as log:
        for i in range(3):
            log.append("r", "e", {"i": i})
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    assert AuditLog.verify(path) == (True, None)


# --- Testes derivados de mutantes sobreviventes (mutmut, 2026-12-10) ---
GEN = "0" * 64
_CANON = (
    '{"data":{"k":"Á"},"event":"e","prev_hash":"' + GEN + '","run_id":"r","seq":0,'
    '"ts":"2026-12-10T00:00:00Z"}'
)


def test_digest_is_canonical_utf8_json(tmp_path: Path) -> None:
    """Especificação literal do hash: JSON ordenado, compacto, UTF-8 sem escape."""
    expected = hashlib.sha256(_CANON.encode("utf-8")).hexdigest()
    with AuditLog(tmp_path / "a.jsonl", clock=clock) as log:
        assert log.append("r", "e", {"k": "Á"}) == expected


def test_written_line_is_exact(tmp_path: Path) -> None:
    h = hashlib.sha256(_CANON.encode("utf-8")).hexdigest()
    path = tmp_path / "a.jsonl"
    with AuditLog(path, clock=clock) as log:
        log.append("r", "e", {"k": "Á"})
    expected = (
        '{"data": {"k": "Á"}, "event": "e", "hash": "' + h + '", "prev_hash": "' + GEN + '", '
        '"run_id": "r", "seq": 0, "ts": "2026-12-10T00:00:00Z"}\n'
    )
    assert path.read_bytes() == expected.encode("utf-8")


def test_seq_increments_over_many_appends_and_reopen_with_non_ascii(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "dir" / "a.jsonl"  # cria diretórios intermediários
    with AuditLog(path, clock=clock) as log:
        assert log.path == path
        for i in range(4):
            log.append("r", "ação", {"i": i, "t": "Á"})  # "Á" = C3 81: inválido em cp1252
    with AuditLog(path, clock=clock) as log:
        log.append("r", "Á", {})
    seqs = [json.loads(x)["seq"] for x in path.read_text(encoding="utf-8").splitlines()]
    assert seqs == [0, 1, 2, 3, 4]
    assert AuditLog.verify(path) == (True, None)


def test_rewritten_record_with_wrong_seq_detected(tmp_path: Path) -> None:
    """Reescrita com seq errado, prev_hash correto e hash recalculado: deve falhar."""
    path = tmp_path / "a.jsonl"
    with AuditLog(path, clock=clock) as log:
        log.append("r", "a", {})
        log.append("r", "b", {})
    lines = path.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[1])
    del rec["hash"]
    rec["seq"] = 7
    rec["hash"] = _digest(rec)
    lines[1] = json.dumps(rec, sort_keys=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert AuditLog.verify(path) == (False, 1)


def test_redact_keeps_plain_list_items() -> None:
    assert redact(["livre", 3, "Bearer abc.def"]) == ["livre", 3, "[REDACTED]"]


def test_default_clock_is_timezone_aware_utc() -> None:
    assert _utc_now().endswith("+00:00")
