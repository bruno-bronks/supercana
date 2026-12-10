"""Logs JSON estruturados com correlação e métricas em memória (RNF05)."""

import json
import logging
import sys
from collections import Counter
from typing import Any

from biogen import POLICY_VERSION
from biogen.audit import redact


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "policy_version": POLICY_VERSION,
        }
        for key in ("run_id", "agent_id"):
            if hasattr(record, key):
                out[key] = getattr(record, key)
        if hasattr(record, "fields"):
            out["fields"] = redact(record.fields)
        return json.dumps(out, ensure_ascii=False)


class _CurrentStderrHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """Sempre grava no sys.stderr atual (redirecionamentos e capturas de teste)."""

    @property  # type: ignore[override]
    def stream(self) -> Any:
        return sys.stderr

    @stream.setter
    def stream(self, _value: Any) -> None:
        pass


class _ContextAdapter(logging.LoggerAdapter[logging.Logger]):
    def process(self, msg: Any, kwargs: Any) -> tuple[Any, Any]:
        kwargs.setdefault("extra", {}).update(self.extra or {})
        return msg, kwargs


def get_logger(name: str, *, run_id: str, agent_id: str = "orchestrator") -> _ContextAdapter:
    logger = logging.getLogger(name)
    if not any(isinstance(h.formatter, JsonFormatter) for h in logger.handlers):
        handler = _CurrentStderrHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(logging.INFO)
    return _ContextAdapter(logger, {"run_id": run_id, "agent_id": agent_id})


class Metrics:
    def __init__(self) -> None:
        self._c: Counter[str] = Counter()

    def inc(self, name: str, value: int = 1) -> None:
        if value < 0:
            raise ValueError("incremento negativo")
        self._c[name] += value

    def snapshot(self) -> dict[str, int]:
        return dict(self._c)
