"""REQ: RNF05 — logs estruturados com correlação e sem segredos."""

import io
import json
import logging
import sys

import pytest

from biogen.observability import JsonFormatter, Metrics, get_logger


def test_json_log_has_correlation_fields_and_redacts(capsys: pytest.CaptureFixture[str]) -> None:
    logger = get_logger("biogen.test", run_id="run-9", agent_id="developer")
    logger.info("chamada", extra={"fields": {"api_key": "x", "tokens": 5}})
    line = capsys.readouterr().err.strip().splitlines()[-1]
    rec = json.loads(line)
    assert rec["run_id"] == "run-9"
    assert rec["agent_id"] == "developer"
    assert rec["policy_version"]
    assert rec["fields"]["tokens"] == 5
    assert rec["fields"]["api_key"] == "[REDACTED]"


def test_formatter_handles_plain_record() -> None:
    rec = logging.LogRecord("n", logging.INFO, __file__, 1, "msg %s", ("a",), None)
    out = json.loads(JsonFormatter().format(rec))
    assert out["message"] == "msg a"
    assert out["level"] == "INFO"


def test_metrics_counters() -> None:
    m = Metrics()
    m.inc("runs")
    m.inc("tokens", 10)
    m.inc("tokens", 5)
    assert m.snapshot() == {"runs": 1, "tokens": 15}
    with pytest.raises(ValueError, match="negativ"):
        m.inc("runs", -1)


def test_logger_follows_current_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    """Regressão: handler criado antes de outro capsys gravava no stderr antigo."""
    get_logger("biogen.reuse", run_id="a").info("primeiro")
    capsys.readouterr()
    buf = io.StringIO()
    old = sys.stderr
    sys.stderr = buf
    try:
        get_logger("biogen.reuse", run_id="b").info("segundo")
    finally:
        sys.stderr = old
    assert '"run_id": "b"' in buf.getvalue()
