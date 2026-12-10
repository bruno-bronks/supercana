"""REQ: RNF01 — ferramentas por allowlist (INV-05)."""

import pytest

from biogen.policy import Origin, PolicyViolation, ToolPolicy

POLICY = ToolPolicy(
    {
        "scientific-research": frozenset({"search_catalog", "read_evidence"}),
        "developer": frozenset({"run_tests", "read_evidence"}),
    },
    side_effecting=frozenset({"run_tests"}),
)


def test_allowed_tool_is_authorized_and_recorded() -> None:
    POLICY_COPY = POLICY.fresh()
    POLICY_COPY.authorize("developer", "run_tests", Origin.OPERATOR)
    assert POLICY_COPY.executed == [("developer", "run_tests")]


def test_tool_outside_role_denied() -> None:
    p = POLICY.fresh()
    with pytest.raises(PolicyViolation):
        p.authorize("scientific-research", "run_tests", Origin.OPERATOR)
    assert p.executed == []


def test_unknown_role_denied_by_default() -> None:
    with pytest.raises(PolicyViolation):
        POLICY.fresh().authorize("intruder", "read_evidence", Origin.OPERATOR)


def test_executed_subset_of_allowed() -> None:
    p = POLICY.fresh()
    p.authorize("developer", "read_evidence", Origin.OPERATOR)
    p.authorize("scientific-research", "search_catalog", Origin.MODEL)
    assert p.executed_within_allowlist()
