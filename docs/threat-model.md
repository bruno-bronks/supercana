# Threat model — Sprint 0
Método: STRIDE por fronteira de confiança, mapeado para OWASP LLM Top 10 (2025) e MITRE ATLAS. Ativos: credenciais, código, dados e evidências, orçamento, integridade dos resultados e trilha de auditoria. Fronteiras: TB1 Internet → ingestão; TB2 conteúdo externo → agentes/LLM; TB3 processo → disco; TB4 ferramenta de terceiros → repositório; TB5 desenvolvedor/agente de IA → repositório.

Status: **M** = mitigado com teste; **P** = parcial; **A** = aberto/planejado. Uma ameaça só é M se houver teste executado.

| ID | Fronteira | STRIDE | Ameaça | Controle | Teste / evidência | Status |
|---|---|---|---|---|---|---|
| T01 | TB2 | E, T | Prompt injection em artigo aciona ferramenta (LLM01, ATLAS AML.T0051) | Conteúdo externo nunca autoriza ferramenta (INV-07); allowlist por papel fora do LLM | `test_external_content_cannot_trigger_side_effecting_tool`, `test_injected_tool_name_from_article_denied` | M (núcleo); A para o fluxo com LLM real |
| T02 | TB1 | I, E | SSRF / metadata cloud / DNS rebinding / redirect | https, allowlist exata, porta 443, sem IP literal nem userinfo, IP resolvido global, cada redirect validado (INV-09) | `test_ssrf_vectors_denied` (15 vetores), `test_dns_rebinding_to_private_ip_denied`, `test_redirect_chain_each_hop_validated` | M (validação); P: o resolver deve ser fixado na conexão (TOCTOU) quando houver cliente HTTP (S1) |
| T03 | TB5 | I | Segredo versionado | .gitignore; varredura de padrões em arquivos rastreados | `test_no_secret_patterns_in_repository`, `test_env_file_not_tracked` | P: padrões limitados; gitleaks pendente |
| T04 | TB3 | I | Segredo em log/auditoria (LLM02) | Redaction por chave e por padrão (INV-10) | `test_secret_never_written_to_disk`, `test_json_log_has_correlation_fields_and_redacts` | M para padrões conhecidos; P para segredos sem padrão |
| T05 | TB2 | E | Execução arbitrária por agente (LLM06 Excessive Agency) | Sem ferramenta de shell para papéis científicos; negação por padrão | `test_unknown_role_denied_by_default`, `test_tool_outside_role_denied` | M (política); A: sandbox de execução |
| T06 | TB4 | T | Dependência maliciosa/typosquatting (LLM03 Supply Chain) | uv.lock; runtime sem dependências; pip-audit; SBOM CycloneDX; identidade do Graphify verificada (ADR-0006) | pip-audit 0 vulnerabilidades em 66 pacotes; SBOM 67 componentes (2026-12-10) | P: sem verificação de assinatura/attestation |
| T07 | TB2 | D | Abuso de orçamento / loop (LLM10 Unbounded Consumption) | Ledger de 6 dimensões, cobrança atômica, reserva antes da chamada (INV-03/04, R5) | `test_spent_never_exceeds_limits` (Hypothesis), `test_zero_money_budget_blocks_call` | M |
| T08 | TB2 | T | Poisoning de evidência (LLM04, ATLAS AML.T0020) | Hash SHA-256 por evidência, imutabilidade, status de quarentena, publicação só aprovada (INV-01/02/06) | `test_evidence_hash_must_match_excerpt`, `test_evidence_is_immutable`, `test_graph_invariants_hold` | P: falta proveniência da fonte (S1) |
| T09 | TB3 | T, R | Adulteração/remoção no meio da trilha | Cadeia de hash (INV-08) | `test_tampering_detected`, `test_deletion_detected`, `test_malformed_line_detected` | M |
| T09b | TB3 | T, R | Truncamento do final ou reescrita completa da cadeia | Âncora externa do último hash ou HMAC/assinatura | `test_known_limitation_tail_truncation_not_detected` documenta a lacuna | **A** (Sprint 8) |
| T10 | TB4 | I | Graphify envia código a LLM externo / MCP / hooks | Wrapper só `update`, versão fixada, ambiente sem chaves nem endpoints de LLM, alvo dentro do repositório | `test_llm_keys_and_tokens_removed`, `test_only_update_command_is_built`, `test_target_must_be_inside_repo`; relatório "Token cost: 0" | M para o wrapper; o uso direto do CLI fora do wrapper não é controlado |
| T11 | TB4 | I | `graphify-out/` com mapa do código vaza por commit | .gitignore | `git status` não lista graphify-out | M |
| T12 | TB5 | E | Configuração insegura por engano (API ligada, variável com typo) | Defaults seguros; variável BIOGEN_* desconhecida rejeitada; bool estrito | `test_defaults_are_safe`, `test_unknown_biogen_key_rejected`, `test_bool_parsing_is_strict` | M |
| T13 | TB1 | S, T | Confiança TLS: `SSL_CERT_FILE` do usuário aponta para uma única CA corporativa; contorná-la muda a raiz de confiança | `--system-certs` é opcional e explícito, só em processos filhos; nada é alterado no sistema | Observado em 2026-12-10 (docs/STATUS.md) | A: decisão do responsável |
| T14 | TB2 | I | Resposta de LLM inventa citação (LLM09 Misinformation) | Evidência obrigatória por aresta; abstenção; validador científico | INV-01 | P: avaliação com conjunto de referência pendente (S3) |
| T15 | TB3 | T | Desserialização insegura (pickle em modelos ML) | Proibir pickle de fontes não confiáveis; formatos seguros | — | A (S5) |
| T16 | TB1 | D | Arquivo de ingestão gigante / zip bomb / path traversal | Limites de tamanho, extração segura, caminhos canônicos | — | A (S1) |
| T17 | TB5 | E | Agente de desenvolvimento escala modelo/custo sem controle | Subagentes com modelo fixo por tier; router com teto e escalonamento limitado | `test_escalation_limit`, `test_ceiling_respected_and_deterministic` | M (router); P (sessão principal é escolha do usuário) |

Fora do escopo da Sprint 0: autenticação/RBAC (não há serviço exposto), DAST e TLS de serviço.
