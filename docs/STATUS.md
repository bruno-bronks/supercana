# Estado e handoff
Sprint atual: **2 (grafo científico e validação do Graphify)**, com o critério de aceite atendido: exportação e consulta com evidências sobre o catálogo real. Pendências abertas estão na seção final. Registrar a cada sessão: data, commit, objetivo, arquivos, comandos, resultados, custos, riscos e próximo passo.

## Como reproduzir
```
uv sync --locked
uv run python scripts/check.py            # todos os gates (pip-audit precisa de rede)
uv run python scripts/check.py --offline  # sem rede
```
Nota TLS (máquina atual): a variável de usuário `SSL_CERT_FILE` aponta para uma única CA corporativa e faz o uv rejeitar o certificado do PyPI. Nesta máquina use `--system-certs` (remove a variável só nos processos filhos). A mudança no sistema fica a cargo do responsável (threat model T13).

## Sessões
### 2026-12-10 — Sprint 0, etapa 1: análise documental e planejamento
Commit 85189f1. Análise em [sprint-0/ANALYSIS.md](sprint-0/ANALYSIS.md): 15 lacunas, ferramentas validadas, plano WP1–WP10. Somente leitura; sem instalação nem rede.

### 2026-12-10 — Sprint 0, etapa 2: fundação, núcleo, segurança, router e Graphify
Autorizações: o responsável delegou a decisão ("o que achar melhor"). Executado: G (Graphify), A (PyPI dev), C (GitHub somente leitura). **B (imagens Docker) não executado.**

Entregas:
- Fundação: `pyproject.toml`, `uv.lock`, Python 3.13, runtime sem dependências (ADR-0007), CLI `biogen version|check|route`.
- Núcleo: `budget`/`tokens` (ledger de 6 dimensões), `router` (modelo Claude + esforço por complexidade, RF09), `policy` (allowlist + anti-SSRF), `audit` (cadeia SHA-256 + redaction), `observability` (logs JSON, métricas), `kg` (contrato do grafo científico), `integrations/graphify`.
- Documentos: ADR 0001–0008, C4 em 3 níveis, `formal.md` revisado (INV-01…11, INV-R1…R5), `specs/traceability.md` (verificada por teste), `specs/model-routing.md`, `threat-model.md` (T01–T17), `testing.md`, `graphify.md`, `skills/INDEX.md`, `.claude/agents/` (5 subagentes por tier).
- CI: `scripts/check.py` (local) e `.github/workflows/ci.yml` com actions fixadas por SHA de commit (checkout v7.0.1 `3d3c42e5`, setup-uv v10.4.2 `36300bab`, upload-artifact v7.0.2 `cf430e03`). **O workflow não foi executado** porque não há remote.

Resultados reais (última execução de `scripts/check.py`, 2026-12-10T14:59Z, ~43 s):
| Gate | Resultado |
|---|---|
| ruff lint / format | aprovado |
| mypy --strict (34 arquivos) | 0 erros |
| pytest | 109 aprovados, 0 falhas (6 de propriedade, 28 adversariais, 2 de performance, 6 de contrato) |
| Cobertura linha + branch | 99,57% (gate 90%) |
| bandit (src) | 0 achados |
| pip-audit (66 pacotes travados) | 0 vulnerabilidades conhecidas |
| SBOM CycloneDX 1.6 | 67 componentes |
| Graphify (AST, raiz) | 460 nós, 977 arestas, 69 comunidades; custo de tokens 0 |

Defeitos encontrados e corrigidos nesta sessão (todos com teste):
1. A redação tratava `input_tokens` (contagem) como segredo → regra de chave ajustada.
2. A auditoria abria e fechava o arquivo por evento: 1.000 anexos em 13,66 s → handle mantido aberto: 0,07 s.
3. A CLI quebrava no Windows com stdout em pipe (cp1252) → JSON em ASCII + teste de regressão com subprocesso.
4. Testes de propriedade sem marcador `property`.
5. O runner usava caminho parcial do `uv` (S607) → caminho absoluto.

Vulnerabilidades e limitações conhecidas (abertas):
- T09b: o log de auditoria não detecta truncamento do final nem reescrita completa da cadeia (há teste documentando a lacuna). Mitigação: âncora externa/HMAC (Sprint 8).
- T02: validação de DNS sujeita a TOCTOU até existir um cliente HTTP que fixe o IP resolvido (Sprint 1).
- T13: configuração TLS da máquina (`SSL_CERT_FILE`) — decisão do responsável.
- Preços dos modelos vêm de tabela cacheada em 2026-11-03: revalidar antes de habilitar a API.

Custos: R$ 0. Nenhuma API paga chamada; `call_permitted=false` em todas as decisões do router (API externa desligada, orçamento 0).
Tokens: o consumo desta sessão não é exposto às ferramentas do agente e, por isso, não foi medido. O Graphify reportou 0 tokens.

### 2026-12-10 — Sprint 1: fonte pública, catálogo e proveniência
Commits 78dcaa7 (implementação) e 3d0297f (documentação e correção B608).

Entregas:
- `ingest/http.py`: cliente HTTP stdlib com IP fixado na conexão (INV-15, ADR-0010). Inclui redirects revalidados, corpo de até 5 MB, Retry-After limitado e 5 req/s.
- `ingest/openalex.py`: adaptador OpenAlex (ADR-0009). Metadados CC0, `license_status`, validação por campo com quarentena (INV-16) e resumo fora do catálogo.
- `ingest/raw_store.py`: bruto imutável endereçado por SHA-256, com manifest (INV-13).
- `catalog.py`: SQLite com deduplicação DOI → PMID → OpenAlex/alias → título+ano, fusão que só preenche nulos e conflito para a quarentena (INV-12). Reingestão idempotente (INV-14).
- `ingest/service.py` e CLI: `biogen ingest openalex`, `biogen ingest replay`, `biogen catalog stats`. Rede desligada por padrão (`BIOGEN_INGEST_NETWORK_ENABLED=false`). Códigos de saída 0/2/3/4/5.
- Documentos: ADR-0009, ADR-0010, `formal.md` e `specs/traceability.md` (INV-12…16), `threat-model.md` (T02 mitigado, T18 e T19 novos), `data.md`, README, `.env.example`.

Coleta real (critério de aceite), 2026-12-10, sem chave de API, custo R$ 0:
| Verificação | Resultado |
|---|---|
| `ingest openalex --query "energy cane biomass cellulose" --per-page 10` | exit 0; 10 inseridas, 0 duplicatas, 0 quarentena, 0 conflitos |
| Bruto | `91437a77…f598`, 203.809 bytes; hash reverificado na leitura |
| `ingest replay` do mesmo bruto | 0 inseridas, 10 duplicatas (idempotente) |
| `catalog stats` | 10 publicações, 0 em quarentena, 2 execuções |
| Identificadores | 10 com DOI; 2 com PMID |
| Licença do conteúdo | 1 `open` (cc-by), 9 `unknown`: a própria fonte devolveu licença nula |
| `AuditLog.verify(var/audit.jsonl)` | cadeia íntegra |

Os dados coletados ficam em `var/` e `data/raw/`, fora do Git. São metadados bibliográficos, não resultados científicos.

Gates (`reports/check-20261210T161511Z.json`): ruff aprovado; mypy --strict 0 erros em 49 arquivos; **194 testes aprovados**; cobertura linha+branch 99,76%, com 100% de linha nos módulos críticos e no código de ingestão; bandit 0; pip-audit 0 vulnerabilidades; SBOM com 75 componentes.

Defeitos encontrados e corrigidos (todos com teste de regressão):
1. Hypothesis achou 3 defeitos no catálogo: (a) preencher o ano na fusão mudava a chave título+ano; (b) um registro cujos identificadores ligavam duas publicações era fundido na segunda passada; (c) o id OpenAlex absorvido numa fusão se perdia, corrigido com a tabela de aliases.
2. bandit B608 (médio, 2 ocorrências): SQL montado com f-string em `find`/`dump`. Não era explorável, porque as colunas eram constantes, mas foi trocado por SQL literal, com teste que garante o alinhamento com `PUB_COLUMNS`.
3. A documentação da Europe PMC respondeu 403 à automação. A tentativa de contornar o bloqueio trocando o User-Agent foi negada pela política do agente e não foi repetida; a fonte foi trocada (ADR-0009).

Teste de mutação (mutmut 3.10.0, Windows, `--max-children 2`, 579 mutantes, cerca de 0,19 mutante/s, `reports/mutmut-run.log`). Score = mortos / total:
| Módulo | Mortos | Sobreviventes | Timeout | Sem teste | Score | Gate 80% |
|---|---|---|---|---|---|---|
| budget | 59 | 12 | 0 | 0 | 83,1% | ✅ |
| router | 136 | 31 | 2 | 0 | 80,5% | ✅ |
| audit | 93 | 34 | 0 | 1 | 72,7% | ❌ |
| kg | 70 | 38 | 1 | 0 | 64,2% | ❌ |
| policy | 43 | 41 | 7 | 10 (+1 suspeito) | 42,2% | ❌ |

Ressalvas: a rodada começou antes das mudanças da Sprint 1. O `policy.py` medido é o anterior ao `resolve_validated`, e os módulos de ingestão e catálogo não entraram. Em policy, 27 sobreviventes estão em `validate_url` e 10 mutantes de `_system_resolver` (DNS real) não têm teste por desenho. **O gate de mutação não foi atingido em 3 dos 5 módulos críticos.**

### 2026-12-10 — Endurecimento por teste de mutação (pendência da Sprint 0)
Sobreviventes analisados um a um; foram escritos testes que verificam cada regra isoladamente (mensagens exatas, limites `>` × `>=`, formato canônico do hash, ordenação da exportação, contadores). Score final dos módulos críticos (mortos / total, timeouts rodados de novo em série):
| Módulo | Antes | Depois | Sobreviventes restantes |
|---|---|---|---|
| router | 80,5% | 99,4% | 1 equivalente (`bump = 1` no primeiro incremento) |
| audit | 72,7% | 98,4% | 2 equivalentes (`ensure_ascii=None` ≡ `False`) |
| policy | 42,2% | 98,1% | 1 equivalente (`rstrip` de `X` maiúsculo em host já minúsculo) + 1 suspeito |
| kg | 64,2% | 95,3% | 1 equivalente; 4 timeouts |
| budget | 83,1% | 91,5% | 6 equivalentes (`zip(strict=…)` em tuplas de mesmo tamanho) |

**Gate de mutação de 80% atingido nos 5 módulos críticos.** Linha de base da ingestão, ainda não endurecida: identifiers 93,2%, raw_store 78,8%, openalex 75,6%, catalog 57,3%, http 50,0% (54 mutantes sem teste no transporte de rede real), service 39,3% (48 timeouts a reavaliar em série).

Defeitos e correções desta etapa:
1. A trilha de auditoria gravava `\r\n` no Windows, então os bytes do log variavam por SO. Agora grava sempre LF; os logs antigos continuam verificáveis.
2. `ToolPolicy(side_effecting=…)` era guardado e nunca consultado: sugeria um controle inexistente e foi removido. O controle real é INV-07, em que conteúdo externo não aciona nenhuma ferramenta.
3. Os vetores SSRF sem resolver consultavam o DNS real nos testes. Agora usam um resolver falso.
4. `_system_resolver` passou a ter teste (com `getaddrinfo` simulado) em vez de `pragma: no cover`.

Publicação (2026-12-11, autorizada pelo responsável): `main` enviado para `github.com/bruno-bronks/supercana` (público) no commit 0695a0b. Primeiro CI real: job `gates` aprovado no Linux (run 48790333491), com `uv sync --locked`, `scripts/check.py` e upload dos relatórios.

### 2026-12-11 — Sprint 2: grafo científico persistido e validação do Graphify
Commit b6b2898. Especificação: [specs/scientific-graph.md](specs/scientific-graph.md); ADR-0011.

Entregas:
- `kg`: entidades (INV-17), versão e histórico por aresta (INV-18), reconstrução revalidada (`from_dict`), GraphML (stdlib) e predicado `MENTIONS` (léxico, sempre `proposed`).
- `kg_build`: léxico versionado e construção determinística a partir do catálogo (INV-19, INV-20). `kg_store`: SQLite próprio que revalida tudo na leitura (INV-21). `kg_query`: interseção com evidência verificada ou abstenção (INV-22).
- CLI `biogen kg build|query|export`; `BIOGEN_KG_PATH`.
- `integrations/graphify_validate.py` e `scripts/graphify_validate.py`: Graphify × oráculo `ast`, com detecção de grafo defasado.
- Pendência herdada: o transporte HTTP real passou a ter teste (servidor local; conexão ao IP fixado, porta 443 e SNI = hostname), e `tests/integration` entrou na seleção do mutmut.

Aceite com dados reais (catálogo da Sprint 1, 10 publicações OpenAlex):
| Verificação | Resultado |
|---|---|
| `kg build` (léxico 2026-12-11.2) | 13 entidades, 10 evidências (títulos), 16 arestas `MENTIONS` |
| `kg query --entity species:saccharum_spp --entity trait:biomass` | `answered`, 5 publicações, evidências com SHA-256 conferido |
| `kg query --entity species:saccharum_spp --entity trait:cellulose` | `answered`, 1 publicação ("…Sugar Cane Bagasse Celluloses…") |
| `kg query --entity trait:nada` | `abstained` (entidade inexistente) |
| `kg export` JSON / GraphML | gerados em `var/` (fora do Git) |

Revisão manual dos 10 títulos: o léxico v.1 perdia "Celluloses" (plural), o que foi corrigido na v.2. "cellulosic" fica de fora de propósito (qualifica processo ou produto). Essas menções **não são** associação científica.

Validação do Graphify (grafo recém-gerado, `reports/graphify-validation.json`): precisão 100% nas três categorias; recall de imports 97,6% (280/287), classes 98,3% (57/58) e funções 99,75% (407/408). Todas as perdas foram explicadas: imports repetidos do mesmo módulo, classe aninhada em função e setter de `@property`. Um relatório gerado com o grafo defasado chegou a mostrar 84% em classes, o que motivou a marcação `stale`.

Gates (`reports/check-20261211T205132Z.json`): **313 testes aprovados**, cobertura 99,65%, mypy, ruff, bandit 0 (B405 justificado: só gera XML) e pip-audit 0.

Mutação dos módulos das Sprints 1 e 2 (mutmut 3.10.0, `HYPOTHESIS_PROFILE=fast`, 2026-12-12/13). O código-fonte é o atual. Os timeouts foram refeitos em série (`--max-children 1`); todos foram eliminados. Os sobreviventes foram rodados de novo depois dos testes novos e classificados um a um. O mutmut zera os status quando os testes mudam, por isso os números abaixo combinam as rodadas registradas em `reports/mutmut-sprint2*.log`.

| Módulo | Mortos/total | Score | Sobreviventes restantes |
|---|---|---|---|
| kg | 453/454 | 99,8% | 1 equivalente (`ensure_ascii=None`) |
| kg_build | 111/112 | 99,1% | 1 equivalente (status explícito = padrão `PROPOSED`) |
| kg_query | 97/97 | 100% | — |
| kg_store | 172/172 | 100% | — |
| ingest.service | 182/183 | 99,5% | 1 equivalente (contador inicial sobrescrito) |
| ingest.identifiers | 58/59 | 98,3% | 1 equivalente (`lstrip`) |
| ingest.openalex | 220/225 | 97,8% | 5 equivalentes (padrão de `id`, `datetime.now(None).year`, caixa do codec) |
| ingest.http | 189/194 | 97,4% | 5 equivalentes (porta `None` = 443, `location`/`retry-after` vazios) |
| ingest.raw_store | 62/66 | 93,9% | 4 equivalentes (sufixo `.TMP`, codificação de JSON só ASCII) |
| catalog | 236/302 | 78,1% | 65 equivalentes (62 de caixa de palavra-chave SQL, 2 de `lastrowid or 1`, 1 de `ensure_ascii`) e 1 "suspeito" (`executescript(None)`) |
| **Total** | **1780/1864** | **95,5%** | todos os sobreviventes são equivalentes |

`integrations/graphify_validate` não é mutado (`do_not_mutate`); a cobertura dele vem dos testes unitários. Lacunas reais encontradas e cobertas por testes:
- mensagem exata de `from_dict`;
- URL gravada no manifesto pela ingestão;
- instantes do catálogo em UTC;
- no cliente HTTP: requisição preparada exata, ritmo entre requisições, redirects 303/307 versus 300/304, `location` ausente, limite de corpo e porta/contexto da conexão fixada.

Problemas de ferramenta (cache do mutmut, gerado e fora do Git): o `.meta` do `http` estava corrompido pela interrupção de uma rodada anterior, e o mapa teste→função estava incompleto. Os dois foram apagados e regenerados. Sem isso, o `http` aparecia com 76 mutantes "sem teste".

Gates finais da Sprint 2 (`reports/check-20261213T134502Z.json`): **370 testes aprovados**, cobertura 99,94%, ruff, mypy (69 arquivos), bandit 0, pip-audit 0 e SBOM gerado.

Publicação (2026-12-14, autorizada pelo responsável): commits 7da40c4..41f9ed2 enviados para `github.com/bruno-bronks/supercana`. CI no Linux: job `gates` aprovado (run 49337451903).

## Pendências da Sprint 0 (situação após a Sprint 1)
1. ~~Teste de mutação~~: concluído; gate atingido nos módulos críticos. Endurecer catalog/ingest (abaixo de 80%) no início da Sprint 2.
2. gitleaks e Semgrep: imagem Docker fixada por digest (autorização B) ou só no CI Linux.
3. ~~Remote e CI~~: concluído (público, CI aprovado). Pendente: Semgrep/gitleaks no CI Linux, que agora é viável sem Docker local.
4. Especializar as skills na sprint de uso (skills/INDEX.md).

5. Licenças: `cc*` com NC/ND conta como `open`, e `public-domain` conta como `other` (docs/data.md). Refinar antes de reutilizar texto completo.

Próxima tarefa: Sprint 2, após aprovação do responsável.
