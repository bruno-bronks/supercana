"""Valida graphify-out/graph.json contra o oráculo ast e grava reports/graphify-validation.json.

Uso: uv run python scripts/graphify_validate.py   (rode scripts/graphify_code.py antes)
"""

import json
import sys
from pathlib import Path

from biogen.integrations.graphify_validate import validate

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    graph = ROOT / "graphify-out" / "graph.json"
    if not graph.exists():
        print(json.dumps({"status": "error", "error": "rode scripts/graphify_code.py antes"}))
        return 2
    report = validate(ROOT, graph, ["src", "scripts", "tests"])
    out = ROOT / "reports" / "graphify-validation.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    status = "stale" if report["stale"] else "completed"
    print(json.dumps({"status": status, "out": str(out.relative_to(ROOT)), **report["scores"]}))
    return 3 if report["stale"] else 0


if __name__ == "__main__":
    sys.exit(main())
