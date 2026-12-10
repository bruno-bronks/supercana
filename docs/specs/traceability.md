# Matriz de rastreabilidade
Verificada automaticamente por `tests/unit/test_docs.py`: todo invariante precisa apontar para um teste existente.

## Invariantes → testes
| INV | Requisito | Testes |
|---|---|---|
| INV-01 | RF03 | `tests/unit/test_kg.py::test_edge_requires_existing_non_empty_support` `tests/property/test_kg_props.py::test_graph_invariants_hold` |
| INV-02 | RF03 | `tests/unit/test_kg.py::test_only_approved_edges_can_be_published` `tests/property/test_kg_props.py::test_graph_invariants_hold` |
| INV-03 | RF06, RNF07 | `tests/property/test_budget_props.py::test_spent_never_exceeds_limits` |
| INV-04 | RF06 | `tests/unit/test_budget.py::test_exceeding_any_dimension_denies_without_state_change` `tests/property/test_budget_props.py::test_spent_never_exceeds_limits` |
| INV-05 | RNF01 | `tests/unit/test_policy.py::test_executed_subset_of_allowed` `tests/unit/test_policy.py::test_tool_outside_role_denied` |
| INV-06 | RF01, RF03 | `tests/unit/test_kg.py::test_evidence_hash_must_match_excerpt` `tests/unit/test_kg.py::test_evidence_is_immutable` |
| INV-07 | RNF01 (T01) | `tests/adversarial/test_policy_adversarial.py::test_external_content_cannot_trigger_side_effecting_tool` `tests/adversarial/test_policy_adversarial.py::test_injected_tool_name_from_article_denied` |
| INV-08 | RNF06 (T09) | `tests/unit/test_audit.py::test_tampering_detected` `tests/unit/test_audit.py::test_deletion_detected` `tests/unit/test_audit.py::test_chain_resumes_after_reopen` |
| INV-09 | RNF01 (T02) | `tests/adversarial/test_policy_adversarial.py::test_ssrf_vectors_denied` `tests/adversarial/test_policy_adversarial.py::test_dns_rebinding_to_private_ip_denied` `tests/adversarial/test_policy_adversarial.py::test_redirect_chain_each_hop_validated` |
| INV-10 | RNF01, RNF05 | `tests/unit/test_audit.py::test_secret_never_written_to_disk` `tests/unit/test_observability.py::test_json_log_has_correlation_fields_and_redacts` |
| INV-11 | ADR-0003 | `tests/unit/test_config.py::test_defaults_are_safe` `tests/contract/test_cli_contract.py::test_check_reports_safe_defaults` |
| INV-R1 | RF09 | `tests/property/test_router_props.py::test_more_ambiguity_or_risk_never_lowers_tier` `tests/property/test_router_props.py::test_more_context_never_lowers_tier` |
| INV-R2 | RF09 | `tests/property/test_router_props.py::test_ceiling_respected_and_deterministic` |
| INV-R3 | RF09 | `tests/unit/test_router.py::test_critical_task_denied_when_ceiling_too_low_no_silent_downgrade` `tests/property/test_router_props.py::test_ceiling_respected_and_deterministic` |
| INV-R4 | RF09 | `tests/property/test_router_props.py::test_ceiling_respected_and_deterministic` |
| INV-R5 | RF09, ADR-0003 | `tests/unit/test_router.py::test_external_disabled_means_no_call_permitted` `tests/unit/test_router.py::test_authorize_call_charges_budget_atomically` `tests/unit/test_router.py::test_zero_money_budget_blocks_call` |

## Requisitos ainda sem implementação
RF01 (ingestão), RF02 (catálogo), RF04 (pesquisa híbrida), RF05 (orquestração), RF07 (dashboard) e RF08 (predição) seguem o roadmap (Sprints 1–7).
