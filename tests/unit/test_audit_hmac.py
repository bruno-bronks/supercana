"""HMAC por evento e âncora externa (Sprint 8, T09b, INV-48, INV-49). Sem rede."""

import hashlib
import hmac
import json
import os
from pathlib import Path

import pytest

from biogen.audit import (
    GENESIS,
    AuditKey,
    AuditKeyError,
    AuditLog,
    check,
    load_key,
    load_or_create_key,
    mac,
    make_anchor,
)

KEY = AuditKey(key=bytes(range(32)), first_seq=0)
OTHER = AuditKey(key=bytes(32), first_seq=0)


def clock() -> str:
    return "2026-12-17T00:00:00Z"


def write(path: Path, n: int, key: AuditKey | None = KEY) -> None:
    with AuditLog(path, clock=clock, key=key) as log:
        for i in range(n):
            log.append("r", "e", {"i": i})


def lines(path: Path) -> list[dict[str, object]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def dump(path: Path, recs: list[dict[str, object]]) -> None:
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in recs),
        encoding="utf-8",
    )


def rehash(recs: list[dict[str, object]]) -> list[dict[str, object]]:
    """Reescreve a cadeia inteira como faria quem não tem a chave."""
    prev = GENESIS
    out = []
    for i, old in enumerate(recs):
        r = {k: v for k, v in old.items() if k not in {"hash", "mac"}}
        r["seq"], r["prev_hash"] = i, prev
        body = json.dumps(r, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        r["hash"] = prev = hashlib.sha256(body.encode()).hexdigest()
        out.append(r)
    return out


def test_mac_is_hmac_sha256_of_the_hash() -> None:
    h = "a" * 64
    assert mac(KEY, h) == hmac.new(KEY.key, h.encode(), hashlib.sha256).hexdigest()


def test_events_carry_mac_outside_the_hash(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 3)
    for rec in lines(path):
        assert rec["mac"] == mac(KEY, str(rec["hash"]))
    assert AuditLog.verify(path) == (True, None)  # cadeia continua verificável sem chave
    v = check(path, KEY)
    assert (v.ok, v.first_invalid, v.events, v.legacy, v.reason) == (True, None, 3, 0, None)


def test_without_key_no_mac_is_written(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 2, key=None)
    assert all("mac" not in r for r in lines(path))
    assert check(path).ok


def test_edited_event_with_recomputed_hash_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 4)
    recs = lines(path)
    recs[2]["data"] = {"i": 99}
    forged = rehash(recs)
    for r, old in zip(forged, recs, strict=True):
        r["mac"] = old["mac"]  # MACs antigos, sem a chave não há como refazê-los
    dump(path, forged)
    assert AuditLog.verify(path) == (True, None)  # a cadeia sozinha não percebe
    v = check(path, KEY)
    assert (v.ok, v.first_invalid, v.reason) == (False, 2, "MAC inválido")


def test_full_rewrite_without_key_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 3)
    dump(path, rehash(lines(path)))
    v = check(path, KEY)
    assert (v.ok, v.first_invalid, v.reason) == (False, 0, "MAC ausente")


def test_stripping_macs_after_first_seq_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 2, key=None)
    keyed = AuditKey(KEY.key, first_seq=2)
    write(path, 2, key=keyed)
    v = check(path, keyed)
    assert (v.ok, v.events, v.legacy) == (True, 4, 2)
    recs = lines(path)
    del recs[3]["mac"]
    dump(path, recs)
    v = check(path, keyed)
    assert (v.ok, v.first_invalid, v.reason, v.legacy) == (False, 3, "MAC ausente", 2)


def test_wrong_key_or_malformed_mac_fails(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 2)
    assert check(path, OTHER).reason == "MAC inválido"
    recs = lines(path)
    recs[1]["mac"] = 7
    dump(path, recs)
    v = check(path, KEY)
    assert (v.ok, v.first_invalid, v.reason) == (False, 1, "MAC inválido")


def test_broken_chain_is_reported_first(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 3)
    recs = lines(path)
    recs[1]["event"] = "x"
    dump(path, recs)
    v = check(path, KEY)
    assert (v.ok, v.first_invalid, v.reason, v.events) == (False, 1, "cadeia quebrada", 3)


def test_unreadable_line_is_chain_failure(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 1)
    with path.open("a", encoding="utf-8") as fh:
        fh.write("{quebrado\n")
    v = check(path, KEY)
    assert (v.ok, v.first_invalid, v.reason) == (False, 1, "cadeia quebrada")


def test_missing_file_is_empty_and_ok(tmp_path: Path) -> None:
    v = check(tmp_path / "nada.jsonl", KEY)
    assert (v.ok, v.events, v.legacy) == (True, 0, 0)


# --- âncora (INV-49) ---


def test_anchor_detects_tail_truncation(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 3)
    anchor = make_anchor(path, KEY, created_at="T")
    assert anchor == {
        "version": 1,
        "count": 3,
        "last_hash": lines(path)[-1]["hash"],
        "mac": mac(KEY, f"3:{lines(path)[-1]['hash']}"),
        "created_at": "T",
    }
    assert check(path, KEY, anchor).ok
    raw = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(raw[:-1]) + "\n", encoding="utf-8")
    v = check(path, KEY, anchor)
    assert (v.ok, v.first_invalid, v.reason) == (False, 2, "trilha mais curta que a âncora")


def test_anchor_survives_later_appends(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 2)
    anchor = make_anchor(path, KEY, created_at="T")
    write(path, 2)
    assert check(path, KEY, anchor).ok


def test_anchor_detects_rewrite_up_to_its_position(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 3)
    anchor = make_anchor(path, KEY, created_at="T")
    # Reescrita íntegra por quem tem a chave (ex.: chave vazada): só a âncora externa percebe.
    other = tmp_path / "c.jsonl"
    with AuditLog(other, clock=clock, key=KEY) as log:
        for i in (5, 1, 2):
            log.append("r", "e", {"i": i})
    v = check(other, KEY, anchor)
    assert (v.ok, v.first_invalid, v.reason) == (False, 2, "âncora não confere")


def test_forged_anchor_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    write(path, 3)
    anchor = make_anchor(path, KEY, created_at="T")
    v = check(path, KEY, {**anchor, "count": 2})
    assert (v.ok, v.reason) == (False, "âncora inválida")
    v = check(path, KEY, {**anchor, "version": 2})
    assert (v.ok, v.reason) == (False, "âncora inválida")
    v = check(path, None, anchor)
    assert (v.ok, v.reason) == (False, "âncora exige a chave")


def test_anchor_of_empty_log(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    anchor = make_anchor(path, KEY, created_at="T")
    assert (anchor["count"], anchor["last_hash"]) == (0, GENESIS)
    assert check(path, KEY, anchor).ok


# --- chave ---


def test_key_is_created_once_with_first_seq(tmp_path: Path) -> None:
    log, key_path = tmp_path / "a.jsonl", tmp_path / "k" / "sub" / "audit.key"
    write(log, 3, key=None)
    created = load_or_create_key(key_path, log)
    assert (len(created.key), created.first_seq) == (32, 3)
    doc = json.loads(key_path.read_text(encoding="utf-8"))
    assert doc == {"version": 1, "key": created.key.hex(), "first_seq": 3}
    assert load_or_create_key(key_path, log) == created
    assert load_key(key_path) == created
    if os.name == "posix":
        assert key_path.stat().st_mode & 0o777 == 0o600


def test_new_log_starts_keyed_from_zero(tmp_path: Path) -> None:
    created = load_or_create_key(tmp_path / "audit.key", tmp_path / "nada.jsonl")
    assert created.first_seq == 0


@pytest.mark.parametrize(
    "content",
    [
        "{",
        '{"version": 2, "key": "' + "0" * 64 + '", "first_seq": 0}',
        '{"version": 1, "key": "zz", "first_seq": 0}',
        '{"version": 1, "key": "' + "0" * 62 + '", "first_seq": 0}',
        '{"version": 1, "key": "' + "0" * 64 + '", "first_seq": -1}',
        '{"version": 1, "key": "' + "0" * 64 + '", "first_seq": "0"}',
        '{"version": 1, "key": "' + "0" * 64 + '"}',
        "[]",
    ],
)
def test_malformed_key_file_is_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "audit.key"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(AuditKeyError, match=r"^chave de auditoria inválida$"):
        load_key(path)
    with pytest.raises(AuditKeyError):
        load_or_create_key(path, tmp_path / "a.jsonl")


def test_missing_key_file(tmp_path: Path) -> None:
    with pytest.raises(AuditKeyError, match="chave de auditoria ausente"):
        load_key(tmp_path / "nada.key")


def test_key_repr_hides_secret() -> None:
    assert KEY.key.hex() not in repr(KEY)
