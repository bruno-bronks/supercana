"""Servidor real com login OIDC do Keycloak local e dados SINTÉTICOS, para o e2e da pilha.

Só para testes (Sprint 11, etapa 5): instantâneo sintético de tests/snapshot_fixture.py, rascunho
de curadoria e fonte sintéticos dos testes de contrato (transporte falso, nenhuma rede externa),
tudo num diretório temporário apagado ao sair. O login vem de BIOGEN_OIDC_* (Keycloak da pilha).
Escuta só em 127.0.0.1. Uso (scripts/stack_e2e.py chama):

    uv run python scripts/serve_stack_fixture.py --port 8765 [--web-dir web/dist]
"""

import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from tests.contract import test_cli_curation as tcc  # noqa: E402
from tests.snapshot_fixture import SNAP, TOKEN  # noqa: E402

from biogen import api, cli, web_static  # noqa: E402
from biogen.config import Settings  # noqa: E402


def prepare(root: Path, mp: pytest.MonkeyPatch) -> Path:
    """Mesmo preparo de `test_web_review.ready`: fonte buscada com transporte falso."""
    for key, name in (
        ("BIOGEN_RAW_DIR", "raw"),
        ("BIOGEN_CATALOG_PATH", "c.sqlite"),
        ("BIOGEN_AUDIT_PATH", "a.jsonl"),
        ("BIOGEN_INVENTORY_PATH", "inv.sqlite"),
    ):
        mp.setenv(key, str(root / name))
    mp.setenv("BIOGEN_INGEST_NETWORK_ENABLED", "true")
    fake = tcc.Fake(tcc.HIT, tcc.XML)
    real = tcc.SafeHttpClient

    def factory(
        hosts: frozenset[str], *, limits: object = None, transport: object = None
    ) -> object:
        return real(
            hosts,
            transport=fake,
            resolver=lambda _h: ["193.62.193.80"],
            timing=tcc.Timing(sleep=lambda _s: None),
            limits=limits,  # type: ignore[arg-type]
        )

    mp.setattr(tcc.cc, "SafeHttpClient", factory)
    with contextlib.redirect_stdout(io.StringIO()):
        code = cli.main(["curation", "fetch", "--doi", tcc.DOI])
    if code != 0:
        raise SystemExit(f"preparo da fonte sintética falhou ({code})")
    mp.setenv("BIOGEN_INGEST_NETWORK_ENABLED", "false")
    drafts = root / "drafts"
    drafts.mkdir()
    (drafts / "lote-sintetico.jsonl").write_text(json.dumps(tcc.ROW) + "\n", encoding="utf-8")
    return drafts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--web-dir", default=str(ROOT / "web" / "dist"))
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as mp:
        root = Path(tmp)
        drafts = prepare(root, mp)
        web = cli._web_auth(Settings.from_env(os.environ), drafts)
        if web is None:
            raise SystemExit("BIOGEN_OIDC_* ausente: a pilha precisa do login")
        server = api.make_server(
            SNAP, TOKEN, "127.0.0.1", args.port, static=web_static.load(Path(args.web_dir)), web=web
        )
        print(f"pilha-fixture em http://127.0.0.1:{server.server_address[1]}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            audit = root / "a.jsonl"
            if audit.exists():  # evidência do e2e: eventos de login e revisão, sem token
                events = [json.loads(x)["event"] for x in audit.read_text("utf-8").splitlines()]
                print(json.dumps({"audit_events": events}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
