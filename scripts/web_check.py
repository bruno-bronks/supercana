"""Gates do front-end (Sprint 11; ADR-0021). Uso:

    uv run python scripts/web_check.py [--ci]

Etapas: (npm ci, só com --ci) → typecheck → vitest → build → npm audit (alto ou crítico
reprova) → SBOM → fumaça: a API real sobe em 127.0.0.1 com o build e entrega `/`, os arquivos
citados pelo index.html e `/v1/health`, com a CSP da interface → Playwright (Chromium) contra o
servidor real com instantâneo sintético (com --ci, instala o navegador antes). Grava
reports/web-check-<UTC>.json.
"""

import argparse
import json
import re
import shutil
import subprocess  # nosec B404 - comandos fixos, sem shell
import sys
import threading
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
REPORTS = ROOT / "reports"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from tests.snapshot_fixture import SNAP, TOKEN  # noqa: E402

from biogen import api, web_static  # noqa: E402

_REF = re.compile(r'(?:src|href)="([^"]+)"')


def _npm() -> str:
    found = shutil.which("npm.cmd") or shutil.which("npm")
    if not found:
        sys.exit("npm não encontrado no PATH")
    return found


def run(name: str, args: list[str]) -> dict[str, object]:
    started = time.perf_counter()
    proc = subprocess.run(  # noqa: S603  # nosec B603 - lista fixa, sem shell
        args,
        cwd=WEB,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    out = (proc.stdout + proc.stderr).strip().splitlines()
    return {
        "step": name,
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "seconds": round(time.perf_counter() - started, 1),
        "tail": out[-8:],
    }


def audit(npm: str) -> dict[str, object]:
    """Reprova com aviso alto ou crítico; o código de saída do npm sozinho não basta."""
    started = time.perf_counter()
    proc = subprocess.run(  # noqa: S603  # nosec B603 - lista fixa, sem shell
        [npm, "audit", "--json"],
        cwd=WEB,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    seconds = round(time.perf_counter() - started, 1)
    try:
        meta = json.loads(proc.stdout)["metadata"]["vulnerabilities"]
    except (json.JSONDecodeError, KeyError, TypeError):
        tail = ["saída do npm audit sem metadata.vulnerabilities", *proc.stderr.splitlines()[-4:]]
        return {"step": "npm-audit", "ok": False, "seconds": seconds, "tail": tail}
    bad = int(meta.get("high", 0)) + int(meta.get("critical", 0))
    return {
        "step": "npm-audit",
        "ok": bad == 0,
        "seconds": seconds,
        "vulnerabilities": meta,
        "tail": [] if bad == 0 else [f"alto ou crítico: {bad}"],
    }


def sbom(npm: str) -> dict[str, object]:
    """SBOM CycloneDX do lock inteiro (`npm sbom`, embutido no npm).

    A árvore completa entra porque as ferramentas de build também moldam o artefato. Não se usa
    `--omit dev`: no npm 11.11 ele omite `react` e `react-dom` (peer de pacotes de dev), visto
    em 2026-12-24. Por isso a SBOM é conferida contra o `package.json` e o `package-lock.json`.
    """
    started = time.perf_counter()
    proc = subprocess.run(  # noqa: S603  # nosec B603 - lista fixa, sem shell
        [npm, "sbom", "--sbom-format", "cyclonedx"],
        cwd=WEB,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    seconds = round(time.perf_counter() - started, 1)
    try:
        doc = json.loads(proc.stdout)
        got = {(c["name"], c["version"]) for c in doc["components"]}
    except (json.JSONDecodeError, KeyError, TypeError):
        return {"step": "sbom", "ok": False, "seconds": seconds, "tail": ["SBOM inválida"]}
    manifest = json.loads((WEB / "package.json").read_text("utf-8"))
    lock = json.loads((WEB / "package-lock.json").read_text("utf-8"))["packages"]
    locked = {
        (path.rsplit("node_modules/", 1)[1], entry["version"])
        for path, entry in lock.items()
        if path
        and "version" in entry
        # opcional de outra plataforma (ex.: binding nativo do rolldown) não é instalado
        and not (entry.get("optional") and not (WEB / path).is_dir())
    }
    names = {name for name, _ in got}
    problems = [
        f"dependência ausente da SBOM: {n}" for n in manifest["dependencies"] if n not in names
    ]
    problems += [f"pacote do lock ausente da SBOM: {n}@{v}" for n, v in sorted(locked - got)]
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "sbom-web.cdx.json").write_text(proc.stdout, "utf-8")
    return {
        "step": "sbom",
        "ok": not problems,
        "seconds": seconds,
        "components": len(got),
        "tail": problems[:8],
    }


def smoke() -> dict[str, object]:
    started = time.perf_counter()
    problems: list[str] = []
    static = web_static.load(WEB / "dist")
    server = api.make_server(SNAP, TOKEN, "127.0.0.1", 0, static=static)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        index = _get(base + "/", problems, "text/html; charset=utf-8")
        refs = _REF.findall(index.decode("utf-8")) if index else []
        if not refs:
            problems.append("index.html não cita nenhum arquivo")
        for ref in refs:
            if not ref.startswith("/assets/"):
                problems.append(f"index.html cita recurso fora de /assets/: {ref}")
            else:
                _get(base + ref, problems, None)
        health = _get(base + "/v1/health", problems, None, csp=False)
        if health and json.loads(health).get("status") != "ok":
            problems.append("/v1/health sem status ok")
    finally:
        server.shutdown()
        server.server_close()
    return {
        "step": "smoke",
        "ok": not problems,
        "seconds": round(time.perf_counter() - started, 1),
        "tail": problems,
    }


def _get(url: str, problems: list[str], ctype: str | None, *, csp: bool = True) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:  # noqa: S310  # nosec B310 - loopback
            body: bytes = resp.read()
            if ctype and resp.headers.get("Content-Type") != ctype:
                problems.append(f"{url}: Content-Type {resp.headers.get('Content-Type')}")
            if csp and resp.headers.get("Content-Security-Policy") != web_static.WEB_CSP:
                problems.append(f"{url}: CSP diferente da interface")
            return body
    except OSError as exc:
        problems.append(f"{url}: {exc}")
        return b""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ci", action="store_true", help="instala com npm ci antes")
    args = ap.parse_args()
    npm = _npm()
    steps: list[dict[str, object]] = []
    if args.ci:
        steps.append(run("npm-ci", [npm, "ci", "--ignore-scripts"]))
    for name, script in (("typecheck", "typecheck"), ("vitest", "test"), ("build", "build")):
        if all(s["ok"] for s in steps):
            steps.append(run(name, [npm, "run", "-s", script]))
    if all(s["ok"] for s in steps):
        steps.append(audit(npm))
        steps.append(sbom(npm))
        steps.append(smoke())
    if all(s["ok"] for s in steps):
        if args.ci:  # navegador do Playwright; localmente já instalado com autorização
            steps.append(
                run(
                    "playwright-install",
                    [npm, "exec", "--", "playwright", "install", "--with-deps", "chromium"],
                )
            )
        if all(s["ok"] for s in steps):
            steps.append(run("e2e", [npm, "run", "-s", "e2e"]))
    ok = bool(steps) and all(s["ok"] for s in steps)
    REPORTS.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = REPORTS / f"web-check-{stamp}.json"
    out.write_text(json.dumps({"ok": ok, "steps": steps}, ensure_ascii=False, indent=2), "utf-8")
    for s in steps:
        print(f"{'ok  ' if s['ok'] else 'FALHA'} {s['step']} ({s['seconds']} s)")
        if not s["ok"]:
            tail = s.get("tail")
            for line in tail if isinstance(tail, list) else []:
                print("      " + str(line))
    print(f"relatório: {out.relative_to(ROOT)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
