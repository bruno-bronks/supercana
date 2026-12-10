"""Gates locais de qualidade e segurança (equivalente ao CI). Uso:

    uv run python scripts/check.py [--offline] [--system-certs]

--offline       pula pip-audit (exige rede para a base de vulnerabilidades)
--system-certs  remove SSL_CERT_FILE e usa o repositório de certificados do SO
                apenas nos processos filhos (ver docs/STATUS.md, nota de TLS)
Grava reports/check-<UTC>.json com status, duração e saída resumida de cada etapa.
"""

import argparse
import json
import os
import shutil
import subprocess  # nosec B404 - comandos fixos, sem shell
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UV = shutil.which("uv") or sys.exit("uv não encontrado no PATH")
REPORTS = ROOT / "reports"

STEPS: list[tuple[str, list[str], bool]] = [
    ("ruff-lint", ["ruff", "check", "."], False),
    ("ruff-format", ["ruff", "format", "--check", "."], False),
    ("mypy", ["mypy"], False),
    (
        "pytest",
        [
            "pytest",
            "-q",
            "--cov",
            "--cov-report=xml:reports/coverage.xml",
            "--junitxml=reports/junit.xml",
        ],
        False,
    ),
    ("bandit", ["bandit", "-q", "-r", "src"], False),
    (
        "pip-audit",
        ["pip-audit", "-r", "reports/requirements-audit.txt", "--disable-pip", "--strict"],
        True,
    ),
    (
        "sbom",
        [
            "cyclonedx-py",
            "environment",
            "--output-format",
            "JSON",
            "-o",
            "reports/sbom.cdx.json",
            ".venv",
        ],
        False,
    ),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--system-certs", action="store_true")
    args = ap.parse_args()
    env = dict(os.environ)
    if args.system_certs:
        env.pop("SSL_CERT_FILE", None)
        env["UV_SYSTEM_CERTS"] = "1"
    REPORTS.mkdir(exist_ok=True)
    export = [
        UV,
        "export",
        "--frozen",
        "--format",
        "requirements-txt",
        "--all-groups",
        "--no-emit-project",
        "-q",
        "-o",
        "reports/requirements-audit.txt",
    ]
    subprocess.run(export, cwd=ROOT, env=env, check=True)  # noqa: S603  # nosec B603 - lista fixa
    results = []
    for name, cmd, needs_net in STEPS:
        if needs_net and args.offline:
            results.append({"step": name, "status": "skipped", "reason": "--offline"})
            continue
        t0 = time.perf_counter()
        proc = subprocess.run(  # noqa: S603  # nosec B603 - lista fixa
            [UV, "run", "--frozen", *cmd],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-5:]
        status = "passed" if proc.returncode == 0 else "failed"
        results.append(
            {
                "step": name,
                "status": status,
                "seconds": round(time.perf_counter() - t0, 2),
                "tail": tail,
            }
        )
        print(f"[{status:7}] {name}")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report = {"timestamp": stamp, "results": results}
    (REPORTS / f"check-{stamp}.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), "utf-8"
    )
    failed = [r["step"] for r in results if r["status"] == "failed"]
    print("FALHOU: " + ", ".join(failed) if failed else "todos os gates passaram")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
