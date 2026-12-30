"""Gate v5: vínculo de identidade e check `panel` (Sprint 15, etapa 2; INV-80, INV-81; ADR-0030).

Painéis, vínculos e observações sintéticos, só para exercitar as regras; não são evidência.
"""

from dataclasses import replace
from typing import Any

from biogen.baseline_gate import (
    MIN_COMMON_MARKERS,
    NO_MARKERS,
    NO_PANEL,
    PANEL_MISSING,
    PROTOCOL_VERSION,
    assess,
)
from tests.gate_marking import PANEL_DATASET, links, panel
from tests.unit.test_baseline_gate_v3 import group_of, report, spread
from tests.unit.test_baseline_gate_v4 import CANE

KEYS = [f"C{i:03d}" for i in range(30)]


def cane(rec: dict[str, Any]) -> dict[str, Any]:
    return group_of(rec, CANE)


def test_protocol_is_v5() -> None:
    assert PROTOCOL_VERSION == "5"
    p = assess({"cultivars": {}}, [])["protocol"]
    assert p["min_common_markers"] == MIN_COMMON_MARKERS == 1000
    assert "nome igual sozinho nunca basta" in p["identity_rule"]


def test_same_dataset_links_automatically() -> None:
    """INV-80: observação do mesmo conjunto do painel, mesma chave: vínculo automático."""
    obs = [{**o, "publication": PANEL_DATASET} for o in spread(30, 3, CANE)]
    rec = assess({"cultivars": {}}, obs, [panel(KEYS)])
    g = cane(rec)
    assert (g["eligible_cultivars"], g["cultivars_with_markers"], g["panels"]) == (30, 30, 1)
    assert g["checks"]["panel"] is True
    assert rec["inputs"]["identity_links"] == 0


def test_same_dataset_without_the_clone_in_the_panel_is_not_a_link() -> None:
    obs = [{**o, "publication": PANEL_DATASET} for o in spread(30, 3, CANE)]
    g = cane(assess({"cultivars": {}}, obs, [panel(KEYS[:10])]))
    assert g["cultivars_with_markers"] == 10


def test_same_name_in_another_source_is_not_a_link() -> None:
    """INV-80: o painel tem o clone, mas a observação vem de outra fonte e não há vínculo."""
    rec = assess({"cultivars": {}}, spread(30, 3, CANE), [panel(KEYS)])
    g = cane(rec)
    assert (g["eligible_cultivars"], g["cultivars_with_markers"]) == (0, 0)
    assert (g["checks"]["panel"], g["panel_problem"]) == (False, NO_PANEL)
    assert NO_MARKERS not in rec["decision"]["reasons"]


def test_evidence_link_marks_only_its_source() -> None:
    obs = spread(30, 3, CANE)
    only_pub0 = [x for x in links(obs, KEYS) if x[0] == "pub0"]
    g = cane(assess({"cultivars": {}}, obs, [panel(KEYS)], only_pub0))
    assert g["cultivars_with_markers"] == 10


def test_link_to_unknown_panel_or_foreign_clone_is_ignored() -> None:
    obs = spread(30, 3, CANE)
    ghost = links(obs, KEYS, sha="b" * 64)
    foreign = links(obs, KEYS)  # o painel só tem C000
    for pans, lin in (([panel(KEYS)], ghost), ([panel(["C000"])], foreign)):
        g = cane(assess({"cultivars": {}}, obs, pans, lin))
        assert g["cultivars_with_markers"] <= 1


def two_panels(obs: list[dict[str, Any]], second: Any) -> dict[str, Any]:
    first = panel(KEYS[:15])
    lin = links(obs, KEYS[:15]) + links(obs, KEYS[15:], sha=second.matrix_sha256)
    return cane(assess(report(30), obs, [first, second], lin))


def test_different_references_fail_the_panel_check() -> None:
    """INV-81: referências diferentes reprovam, mesmo com marcadores em comum."""
    obs = spread(30, 3, CANE)
    other = panel(KEYS[15:], sha="b" * 64, reference=("R570", "2"))
    g = two_panels(obs, other)
    assert g["checks"]["panel"] is False
    assert g["panel_problem"] == "referências diferentes: R570 1; R570 2"
    assert g["passes"] is False


def test_common_markers_threshold_is_exact() -> None:
    """INV-81: 1.000 marcadores comuns passam; 999 não."""
    obs = spread(30, 3, CANE)
    ok = two_panels(obs, panel(KEYS[15:], sha="b" * 64, markers=1500, first=0))
    assert (ok["common_markers"], ok["checks"]["panel"], ok["passes"]) == (1000, True, True)
    short = two_panels(obs, panel(KEYS[15:], sha="b" * 64, markers=1000, first=1))
    assert (short["common_markers"], short["checks"]["panel"]) == (999, False)
    assert short["panel_problem"] == "999/1000 marcadores comuns"


def test_swapped_alleles_are_different_markers() -> None:
    obs = spread(30, 3, CANE)
    base = panel(KEYS[15:], sha="b" * 64)
    swapped = replace(
        base, markers=frozenset((c, p, alt, ref) for c, p, ref, alt in base.markers or ())
    )
    g = two_panels(obs, swapped)
    assert (g["common_markers"], g["checks"]["panel"]) == (0, False)


def test_missing_matrix_fails_the_panel_check() -> None:
    obs = spread(30, 3, CANE)
    gone = replace(panel(KEYS), markers=None)
    g = cane(assess(report(30), obs, [gone], links(obs, KEYS)))
    assert (g["panel_problem"], g["passes"]) == (PANEL_MISSING, False)


def test_panel_check_only_counts_panels_linked_in_the_group() -> None:
    """Um painel ligado só a outro grupo (outra fonte) não entra na interseção deste.

    O vínculo vale para o par fonte e cultivar, em qualquer característica dessa fonte.
    """
    obs = spread(30, 3, CANE)
    press = {
        "publication": "pubF",
        "trait": "trait:fiber",
        "unit": "%",
        "method_class": "press-method",
    }
    fiber = [{**obs[0], **press}]
    other = panel(["C000"], sha="b" * 64, reference=("SP80-3280", "1"))
    lin = links(obs, KEYS) + links(fiber, ["C000"], sha="b" * 64)
    g = cane(assess(report(30), obs + fiber, [panel(KEYS), other], lin))
    assert (g["panels"], g["checks"]["panel"], g["passes"]) == (1, True, True)


def test_reference_name_and_version_are_compared_separately() -> None:
    """ "R570 1" sem versão não é a mesma referência que "R570" versão "1"."""
    obs = spread(30, 3, CANE)
    other = panel(KEYS[15:], sha="b" * 64, reference=("R570 1", ""))
    assert two_panels(obs, other)["checks"]["panel"] is False
