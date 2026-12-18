"""Gera o grafo de código com Graphify sob a política do ADR-0006.

    uv run python scripts/graphify_code.py [alvo=.]

Saída em graphify-out/ (ignorado pelo Git). Não usa LLM, rede, hooks nem MCP.
"""

import json
import os
import shutil
import subprocess  # nosec B404
import sys
from pathlib import Path

from biogen.integrations.graphify import (
    build_command,
    check_version,
    resolve_target,
    sanitized_env,
    summarize_graph,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    exe = shutil.which("graphify")
    if exe is None:
        print("graphify não encontrado no PATH", file=sys.stderr)
        return 1
    env = sanitized_env(os.environ)
    version = subprocess.run(  # noqa: S603  # nosec B603 - executável resolvido, args fixos
        [exe, "--version"], env=env, capture_output=True, text=True, check=False
    ).stdout
    check_version(version)
    target = resolve_target(ROOT, sys.argv[1] if len(sys.argv) > 1 else ".")
    # Falso positivo revisado (Sprint 8): lista sem shell, executável com versão conferida e
    # alvo absoluto confinado ao repositório por resolve_target, sem como virar opção.
    proc = subprocess.run(  # noqa: S603  # nosec B603
        # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args  # noqa: E501
        build_command(exe, target),
        cwd=ROOT,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        return proc.returncode
    candidates = [ROOT / "graphify-out" / "graph.json", target / "graphify-out" / "graph.json"]
    graph = next((c for c in candidates if c.exists()), None)
    if graph is None:
        print("graph.json não encontrado", file=sys.stderr)
        return 1
    print(json.dumps({"graph": str(graph.relative_to(ROOT)), **summarize_graph(graph)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
