"""INV-01 e INV-02 sob sequências arbitrárias de operações."""

import hashlib

import pytest
from hypothesis import given
from hypothesis import strategies as st

from biogen.kg import (
    Edge,
    EdgeStatus,
    Entity,
    EntityType,
    Evidence,
    GraphError,
    KnowledgeGraph,
    Predicate,
)

pytestmark = pytest.mark.property

ids = st.sampled_from([f"e{i}" for i in range(5)])
ops = st.lists(
    st.one_of(
        st.tuples(st.just("ev"), ids),
        st.tuples(st.just("edge"), st.sampled_from(["r1", "r2", "r3"]), st.frozensets(ids)),
        st.tuples(st.just("approve"), st.sampled_from(["r1", "r2", "r3"])),
        st.tuples(st.just("publish"), st.sampled_from(["r1", "r2", "r3"])),
    ),
    max_size=40,
)


@given(ops)
def test_graph_invariants_hold(seq: list[tuple[object, ...]]) -> None:
    g = KnowledgeGraph()
    for n in ("a", "b"):
        g.add_entity(Entity(n, EntityType.TRAIT, n))
    for op in seq:
        try:
            if op[0] == "ev":
                text = f"fixture {op[1]}"
                h = hashlib.sha256(text.encode()).hexdigest()
                g.add_evidence(Evidence(str(op[1]), "s", "l", text, h))
            elif op[0] == "edge":
                support = op[2]
                assert isinstance(support, frozenset)
                g.add_edge(Edge(str(op[1]), "a", Predicate.SUPPORTED_BY, "b", support))
            elif op[0] == "approve":
                g.set_status(str(op[1]), EdgeStatus.APPROVED)
            else:
                g.publish(str(op[1]))
        except GraphError:
            pass
        assert g.edges_have_valid_support()  # INV-01
        assert g.published_within_verified()  # INV-02
        assert g.edges_have_valid_endpoints()  # INV-17
        assert g.versions_match_history()  # INV-18
    assert KnowledgeGraph.from_dict(g.to_dict()).export_json() == g.export_json()  # INV-21
