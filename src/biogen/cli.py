"""CLI mínima: `biogen version|check|route`. Saída sempre JSON em stdout."""

import argparse
import json
import os
import sys
from collections.abc import Sequence

from biogen import __version__
from biogen.budget import Ledger
from biogen.config import ConfigError, Settings
from biogen.router import Ambiguity, ModelRouter, Risk, RoutingDenied, TaskKind, TaskProfile

EXIT_OK, EXIT_CONFIG, EXIT_DENIED = 0, 2, 3


def _emit(obj: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=True) + "\n")  # ASCII: robusto a cp1252


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="biogen")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("version")
    sub.add_parser("check")
    r = sub.add_parser("route", help="decide modelo/esforço sem chamar API")
    r.add_argument("--kind", required=True, choices=[k.value for k in TaskKind])
    r.add_argument("--ambiguity", default="low", choices=[a.name.lower() for a in Ambiguity])
    r.add_argument("--risk", default="low", choices=[x.name.lower() for x in Risk])
    r.add_argument("--input-tokens", type=int, default=0)
    r.add_argument("--max-output-tokens", type=int, default=2000)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.cmd == "version":
        _emit({"name": "biogen", "version": __version__})
        return EXIT_OK
    try:
        settings = Settings.from_env(os.environ)
    except ConfigError as exc:
        _emit({"status": "error", "error": str(exc)})
        return EXIT_CONFIG
    if args.cmd == "check":
        _emit(
            {
                "status": "ok",
                "external_api_enabled": settings.external_api_enabled,
                "limits": settings.limits().__repr__(),
                "model_max_tier": settings.model_max_tier.name.lower(),
            }
        )
        return EXIT_OK
    profile = TaskProfile(
        kind=TaskKind(args.kind),
        ambiguity=Ambiguity[args.ambiguity.upper()],
        risk=Risk[args.risk.upper()],
        input_tokens=max(0, args.input_tokens),
        max_output_tokens=max(0, args.max_output_tokens),
    )
    router = ModelRouter(max_tier=settings.model_max_tier)
    try:
        decision = router.route(profile)
    except RoutingDenied as exc:
        _emit({"status": "denied", "error": str(exc)})
        return EXIT_DENIED
    permitted = ModelRouter.authorize_call(
        decision, Ledger(settings.limits()), external_enabled=settings.external_api_enabled
    )
    _emit({**decision.as_dict(), "call_permitted": permitted})
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
