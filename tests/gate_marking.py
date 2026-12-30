"""Marcação sintética para os testes do gate escritos com chaves soltas (v1 a v4).

O gate v5 (ADR-0030) recebe painéis e vínculos de identidade. Aqui, as chaves marcadas viram um
painel com 1.000 marcadores e um vínculo por evidência para cada observação dessas chaves, o que
reproduz a marcação antiga com a regra nova. Dados sintéticos; não são evidência.
"""

from collections.abc import Iterable, Mapping
from typing import Any

from biogen.baseline_gate import MIN_COMMON_MARKERS, Panel, assess

PANEL_SHA = "a" * 64
PANEL_DATASET = "dataset:doi:10.1000/painel.teste"


def panel(
    clones: Iterable[str],
    *,
    markers: int = MIN_COMMON_MARKERS,
    first: int = 0,
    reference: tuple[str, str] = ("R570", "1"),
    sha: str = PANEL_SHA,
    dataset: str = PANEL_DATASET,
) -> Panel:
    keys = frozenset(("chr1", first + i + 1, "A", "G") for i in range(markers))
    return Panel(sha, dataset, reference[0], reference[1], frozenset(clones), keys)


def links(observations: Iterable[Mapping[str, Any]], keys: Iterable[str], sha: str = PANEL_SHA
          ) -> list[tuple[str, str, str]]:  # fmt: skip
    wanted = frozenset(keys)
    return [(o["publication"], o["cultivar_key"], sha) for o in observations
            if o["cultivar_key"] in wanted]  # fmt: skip


def gate(
    report: Mapping[str, Any],
    observations: Iterable[Mapping[str, Any]],
    markers: Iterable[str] = (),
) -> dict[str, Any]:
    obs, keys = list(observations), frozenset(markers)
    if not keys:
        return assess(report, obs)
    return assess(report, obs, [panel(keys)], links(obs, keys))
