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
| INV-17 | RF03 | `tests/unit/test_kg_graph_v2.py::test_edge_endpoints_must_exist` `tests/property/test_kg_props.py::test_graph_invariants_hold` |
| INV-18 | RF03 | `tests/unit/test_kg_graph_v2.py::test_versions_and_history` `tests/property/test_kg_props.py::test_graph_invariants_hold` |
| INV-19 | RF03 | `tests/unit/test_kg_build.py::test_grounding_checker_detects_ungrounded_mentions` `tests/property/test_kg_build_props.py::test_build_grounded_and_deterministic` |
| INV-20 | RF03 | `tests/unit/test_kg_build.py::test_build_is_deterministic_and_order_independent` `tests/property/test_kg_build_props.py::test_build_grounded_and_deterministic` |
| INV-21 | RF03 | `tests/integration/test_kg_store.py::test_roundtrip_identity_and_meta` `tests/integration/test_kg_store.py::test_tampering_detected_on_load` `tests/property/test_kg_build_props.py::test_store_roundtrip` `tests/unit/test_kg_graph_v2.py::test_from_dict_rejects_tampering` |
| INV-22 | RF03, RF04 | `tests/unit/test_kg_query.py::test_tampered_evidence_is_not_returned` `tests/unit/test_kg_query.py::test_abstains_on_unknown_or_empty` `tests/contract/test_cli_kg.py::test_build_query_export` |
| INV-R1 | RF09 | `tests/property/test_router_props.py::test_more_ambiguity_or_risk_never_lowers_tier` `tests/property/test_router_props.py::test_more_context_never_lowers_tier` |
| INV-R2 | RF09 | `tests/property/test_router_props.py::test_ceiling_respected_and_deterministic` |
| INV-R3 | RF09 | `tests/unit/test_router.py::test_critical_task_denied_when_ceiling_too_low_no_silent_downgrade` `tests/property/test_router_props.py::test_ceiling_respected_and_deterministic` |
| INV-R4 | RF09 | `tests/property/test_router_props.py::test_ceiling_respected_and_deterministic` |
| INV-R5 | RF09, ADR-0003 | `tests/unit/test_router.py::test_external_disabled_means_no_call_permitted` `tests/unit/test_router.py::test_authorize_call_charges_budget_atomically` `tests/unit/test_router.py::test_zero_money_budget_blocks_call` |
| INV-12 | RF02 | `tests/property/test_catalog_props.py::test_unique_ids_and_idempotent` `tests/integration/test_catalog.py::test_identifier_conflict_goes_to_quarantine` `tests/integration/test_catalog.py::test_regression_record_linking_two_rows_is_always_conflict` `tests/integration/test_catalog.py::test_absorbed_openalex_id_becomes_alias` |
| INV-13 | RF01, RNF06 | `tests/unit/test_raw_store.py::test_put_is_content_addressed_and_idempotent` `tests/unit/test_raw_store.py::test_tampered_raw_file_detected` `tests/unit/test_raw_store.py::test_source_name_cannot_escape` |
| INV-14 | RF01, RF02 | `tests/integration/test_catalog.py::test_reingestion_is_idempotent` `tests/property/test_catalog_props.py::test_unique_ids_and_idempotent` `tests/contract/test_cli_contract.py::test_replay_and_stats_contract` |
| INV-15 | RNF01 (T02) | `tests/adversarial/test_http_client.py::test_connects_to_the_validated_ip_only` `tests/adversarial/test_http_client.py::test_private_resolution_never_reaches_transport` `tests/adversarial/test_http_client.py::test_redirect_to_disallowed_host_blocked` |
| INV-16 | RF01 | `tests/unit/test_openalex.py::test_invalid_records_quarantined_with_reason` `tests/unit/test_openalex.py::test_field_level_rejections` `tests/integration/test_catalog.py::test_identifier_conflict_goes_to_quarantine` |

| INV-23 | RF04 (T22) | `tests/unit/test_search.py::test_fts_expression_only_quoted_tokens` `tests/property/test_search_props.py::test_any_text_is_safe_for_fts` `tests/adversarial/test_search_adversarial.py::test_fts_syntax_is_neutralized` |
| INV-24 | RF04 | `tests/unit/test_search.py::test_hybrid_searcher_modes_are_deterministic` `tests/unit/test_graphrag.py::test_deterministic` `tests/property/test_search_props.py::test_graphrag_grounded_bounded_deterministic` |
| INV-25 | RF03, RF04 | `tests/unit/test_graphrag.py::test_doc_outside_graph_is_never_returned` `tests/unit/test_graphrag.py::test_graph_pub_outside_corpus_is_never_returned` `tests/unit/test_graphrag.py::test_expand_levels_and_termination_on_cycles` `tests/unit/test_graphrag.py::test_rejected_edges_are_not_expanded` `tests/property/test_search_props.py::test_graphrag_grounded_bounded_deterministic` |
| INV-26 | RF04, RNF07 (T23) | `tests/unit/test_cache.py::test_tampered_entry_is_discarded` `tests/unit/test_cache.py::test_eviction_keeps_most_recent` `tests/property/test_search_props.py::test_cache_is_transparent` `tests/contract/test_cli_search.py::test_ask_cache_invalidated_when_graph_changes` |
| INV-28 | RF01 (T26, T28) | `tests/unit/test_ena.py::test_url_is_closed_metadata_search` `tests/adversarial/test_inventory_adversarial.py::test_kind_cannot_widen_the_request` `tests/adversarial/test_inventory_adversarial.py::test_file_fields_are_never_requested` `tests/integration/test_ena_service.py::test_end_to_end_and_replay` |
| INV-29 | RF01, RNF02 (T26) | `tests/unit/test_ena.py::test_invalid_records_are_quarantined` `tests/property/test_inventory_props.py::test_every_row_is_accepted_or_quarantined` `tests/unit/test_inventory.py::test_upsert_is_idempotent_and_detects_updates` `tests/integration/test_ena_service.py::test_end_to_end_and_replay` |
| INV-30 | RF02 (T27) | `tests/unit/test_cultivar.py::test_classify_real_values` `tests/property/test_inventory_props.py::test_classify_never_fails_and_named_keys_are_canonical` `tests/adversarial/test_inventory_adversarial.py::test_lookalike_names_are_not_merged` `tests/adversarial/test_inventory_adversarial.py::test_merged_spellings_are_always_exposed` |
| INV-31 | RF02 (T29) | `tests/unit/test_inventory.py::test_invalid_observation_rejects_whole_batch` `tests/unit/test_inventory.py::test_tampered_observation_excerpt_is_flagged` `tests/adversarial/test_inventory_adversarial.py::test_curation_cannot_launder_unsourced_values` |
| INV-32 | RF02, RF08 | `tests/unit/test_inventory_report.py::test_report_is_deterministic_and_json_serializable` `tests/unit/test_inventory_report.py::test_matrix_links_genotype_literature_and_observations` `tests/unit/test_inventory_report.py::test_unverified_observation_is_ignored` |
| INV-27 | RF09, RNF07 | `tests/unit/test_graphrag.py::test_synthesis_is_planned_never_performed` `tests/unit/test_graphrag.py::test_synthesis_respects_tier_ceiling` `tests/contract/test_cli_search.py::test_ask_cache_miss_then_hit_and_no_call` |

## Requisitos ainda sem implementação
RF01 e RF02 têm a primeira fonte (OpenAlex) e o catálogo (Sprint 1). RF03 tem grafo persistido, exportação JSON/GraphML e consulta com evidência (Sprint 2); faltam predicados científicos revisados. RF04 tem busca lexical/vetorial/híbrida e GraphRAG extrativo com abstenção (Sprint 3); a síntese por LLM só é planejada. RF02 ganhou na Sprint 4 o catálogo de cultivares derivado do ENA (identidade, grafias, espécie e fonte) e as observações curadas com unidade e base; as condições de medição dependem de curadoria humana. RF05 (orquestração), RF07 (dashboard) e RF08 (predição) seguem o roadmap (Sprints 1–7).
