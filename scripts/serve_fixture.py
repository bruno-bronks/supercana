"""Servidor real da API com o instantâneo SINTÉTICO dos testes e o build da interface.

Só para testes ponta a ponta (Playwright, Sprint 11): nunca lê dados locais nem o .env, escuta só
em 127.0.0.1 e usa o token sintético de tests/snapshot_fixture.py. Uso:

    uv run python scripts/serve_fixture.py --port 8799 [--web-dir web/dist]
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from tests.snapshot_fixture import SNAP, TOKEN  # noqa: E402

from biogen import api, web_static  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--web-dir", default=str(ROOT / "web" / "dist"))
    args = ap.parse_args()
    server = api.make_server(
        SNAP, TOKEN, "127.0.0.1", args.port, static=web_static.load(Path(args.web_dir))
    )
    print(f"fixture em http://127.0.0.1:{server.server_address[1]}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
