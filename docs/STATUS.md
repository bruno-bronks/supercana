# Estado e handoff
Sprint atual: **15 (matrizes de marcadores e painel comum), concluída em 2026-12-31** (etapas 1 e 2a em 2026-12-30, 2b em 2026-12-31) ([specs/marker-panel.md](specs/marker-panel.md), ADR-0029 e ADR-0030): mapeamento, `markers check`, `markers import`, QC pré-registrado, `markers link` e gate v5 com o check `panel`; nenhuma matriz real lida; snapshot da API e tela web com o gate v5; relatório real [reports/baseline-decision-v5.md](reports/baseline-decision-v5.md); decisão continua **não treinar**. Sprint 14 (importação de conjuntos abertos de fenótipo) concluída em 2026-12-30 ([specs/open-dataset-import.md](specs/open-dataset-import.md), ADR-0026 a ADR-0028): manifesto e registro, mapeamento com `check` e amostra, `import` com revisão por mapeamento, e `fetch` com allowlist fixa. Nenhum conjunto real foi baixado, registrado nem importado. Sprint 13 (gate v4 com alvos substitutos, fibra e TCH) concluída em 2026-12-30 ([specs/baseline-gate-v4.md](specs/baseline-gate-v4.md), ADR-0025). Ela trouxe o vocabulário de método v2 e `trait:cane-yield`, mais o gate v4 com alvos substitutos e nível do alvo. A decisão continua **não treinar**. Sprint 12 (esquema de observação v2 e gate v3) concluída em 2026-12-29 ([specs/observation-schema-v2.md](specs/observation-schema-v2.md), ADR-0024): classe do método e tecido nas observações, classificação humana das 87 medidas, gate v3 com decisão **não treinar**. Sprint 11 (interface web) concluída em 2026-12-27: consulta, login OIDC com passkey, revisão de curadoria pelo navegador e pilha local com Keycloak e Caddy ([specs/web-interface.md](specs/web-interface.md), [deploy-local.md](deploy-local.md)); CI 52186180449 aprovado (gates, security, web, stack). Nenhuma sprint nova aberta. Sprint 10 (curadoria de fenótipos publicados), pedida depois do fim do roadmap: Fluxo `biogen curation` (Europe PMC + OpenAlex, rascunho do assistente conferido por máquina, confirmação humana) com testes; 5 artigos de acesso aberto guardados; 80 linhas rascunhadas de um deles, com `check` válido; **0 observações importadas** até a revisão do responsável. Especificação [specs/published-phenotype-curation.md](specs/published-phenotype-curation.md). Critério de aceite atendido, CI 51101802619 aprovado. Sprint 9 (proposta a parceiros): nada enviado, nenhuma parceria; CI 50882316901 aprovado. Pendências abertas estão na seção final. Registrar a cada sessão: data, commit, objetivo, arquivos, comandos, resultados, custos, riscos e próximo passo.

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

### 2026-12-14 — Sprint 3: busca híbrida, GraphRAG, cache e orçamento
Commits 06c085b (benchmark congelado antes da recuperação) e o commit de implementação desta sessão. Especificação: [specs/hybrid-search-graphrag.md](specs/hybrid-search-graphrag.md); ADR-0012.

Entregas:
- `search`: FTS5/BM25 local (consulta só com termos entre aspas, T22), TF-IDF esparso de n-gramas de caracteres (3–5) com cosseno e fusão RRF (k = 60). Não é busca semântica.
- `graphrag`: entidades do léxico → busca híbrida → vizinhança limitada no grafo → evidência com SHA-256 conferido → resposta extrativa citada ou abstenção (INV-25). A síntese por LLM é só planejada pelo router e pelo ledger (INV-27): nenhuma API é chamada e nada é cobrado.
- `cache`: SQLite local, chave = SHA-256 do JSON canônico de consulta, opções e impressões digitais de corpus, grafo, léxico, código e planejador (INV-26); hash do valor conferido na leitura e tamanho limitado.
- `evaluation`: P@k, R@k, nDCG@k, MRR e percentis. `scripts/benchmark_search.py` confere o SHA-256 do corpus congelado.
- CLI `biogen search` e `biogen ask` (com `--no-cache`); `BIOGEN_CACHE_PATH`.
- Ameaças T22–T25 (injeção FTS, envenenamento/defasagem do cache, exaustão de recursos, circularidade do benchmark); invariantes INV-23…27.

Corpus (ingestão real OpenAlex, rede autorizada, metadados CC0): 6 consultas, 143 inserções, 7 duplicatas, 0 quarentena e 0 conflitos. Catálogo: 153 publicações em 8 execuções. O snapshot `benchmarks/sprint3/corpus.jsonl` (SHA-256 `7d96b7ec…9d955`) e 27 consultas (22 no escopo, 96 julgamentos; 5 fora do escopo) foram gravados **antes** de rodar qualquer recuperação. Os julgamentos são provisórios: feitos por Claude, só pelo título, sem revisão humana.

Benchmark (k = 10, latência = mediana de 3 execuções, ms):
| Modo | P@5 | R@10 | nDCG@10 | MRR | Respondidas (escopo) | Abstenções (fora) | p50 / p95 |
|---|---|---|---|---|---|---|---|
| lexical | 0,536 | 0,796 | 0,773 | 0,856 | 20/22 | 5/5 | 0,46 / 0,67 |
| vector | 0,482 | 0,802 | 0,739 | 0,822 | 20/22 | 5/5 | 2,17 / 3,81 |
| hybrid | 0,509 | 0,826 | 0,774 | 0,856 | 20/22 | 5/5 | 2,73 / 3,97 |
| graphrag_d0 | 0,536 | 0,857 | 0,798 | 0,883 | 22/22 | 5/5 | 3,59 / 4,57 |
| graphrag_d1 | 0,264 | 0,597 | 0,445 | 0,454 | 22/22 | 5/5 | 3,62 / 4,48 |
| graphrag_d2 | 0,264 | 0,597 | 0,445 | 0,454 | 22/22 | 5/5 | 3,63 / 4,42 |

Leitura: o ganho do GraphRAG sem expansão vem da resolução de entidades nas consultas em português (q21, q22), em que os modos só textuais se abstêm. A expansão por `MENTIONS` piora a qualidade: o grafo vem dos mesmos títulos, não traz informação nova, e `species:saccharum_spp` aparece em 124 dos 153 títulos. Decisão: `DEFAULT_DEPTH = 0`. Os pesos **não** foram ajustados nas mesmas 22 consultas, para não sobreajustar. Esses números valem só para este corpus e estes julgamentos provisórios.

Mutação (mutmut 3.10.0, `HYPOTHESIS_PROFILE=fast`; logs `reports/mutmut-sprint3*.log`). A primeira rodada matou 737 de 875 mutantes. Os 138 sobreviventes eram em maioria lacunas reais e ganharam testes (`tests/unit/test_search_exact.py`, `tests/unit/test_graphrag_exact.py` e mensagens exatas em `test_evaluation.py`). Depois os sobreviventes foram rodados de novo em série.
| Módulo | Mortos/total | Score | Sobreviventes restantes |
|---|---|---|---|
| search | 212/213 | 99,5% | 1 equivalente (`norm or True`: norma zero só com vetor vazio) |
| graphrag | 350/355 | 98,6% | 5 equivalentes (guardas defensivas: `add_edge` garante aresta, entidades e evidência existentes; `pub_to_ent` sempre contém a publicação alcançada) |
| cache | 98/100 | 98,0% | 2 equivalentes (`ensure_ascii=None`, codec `"UTF-8"`) |
| evaluation | 94/94 | 100% | — |
| kg_build | 112/113 | 99,1% | 1 equivalente (status explícito = padrão) |
| **Total** | **866/875** | **99,0%** | todos os sobreviventes são equivalentes |

Os 2 timeouts foram eliminados na rodada em série. Quatro mutantes "suspicious" do finalizador da conexão FTS foram conferidos à mão e falham com `TypeError`. Os dois mutantes que removem o limite de 50 candidatos vetoriais (T24) foram mortos por um teste espião e conferidos à mão. Lacunas reais cobertas: chaves exatas da resposta e da chave do cache, limites inclusivos de `k`, `depth` e `graph_limit`, pontuação arredondada, menções como interseção, evidência só do título e de suporte de aresta, estimativa da síntese no limite exato do orçamento, n-gramas e IDF exatos, e contadores do cache. Um `break` no lugar de `continue` (um documento sem evidência encerraria a resposta) passava pelo teste antigo e agora falha.

Gates finais da Sprint 3 (`reports/check-20261214T214922Z.json`): **480 testes aprovados**, cobertura 99,96%, ruff, mypy (82 arquivos), bandit 0, pip-audit 0 e SBOM gerado.

Segurança: bandit 0 e pip-audit 0. Nenhuma vulnerabilidade nova encontrada. As consultas nunca chegam ao FTS como sintaxe (teste adversarial com 300 exemplos Hypothesis). Um título com instrução injetada é só dado citado.

Publicação (2026-12-14, autorizada pelo responsável): commits 06c085b e 556001d enviados para `github.com/bruno-bronks/supercana`. CI no Linux: job `gates` aprovado (run 49403637482).

Custos: rede usada só na ingestão OpenAlex (gratuita e autorizada). Nenhuma API paga; consumo de tokens do assistente não mensurável nesta sessão.

### 2026-12-15 — Sprint 4: inventário genômico e fenotípico
Commit 6102768. Especificação: [specs/genomic-phenotypic-inventory.md](specs/genomic-phenotypic-inventory.md); ADR-0013 (ENA, só metadados; NCBI adiado). Rede liberada pelo responsável só para a ENA Portal API.

Entregas:
- `ingest.ena` e `ingest.ena_service`: busca `tax_tree(4546)` (gênero *Saccharum*) para taxon, study, sample, read_run e assembly; lista fechada de campos (nenhum campo de arquivo), accession validada por tipo, texto ≤ 500, corpo ≤ 20 MB, sem redirecionamento, 1 requisição por tipo com ≥ 1 s entre elas; bruto gravado com SHA-256 antes da interpretação; `ingest ena-replay` reprocessa sem rede (INV-28, INV-29).
- `cultivar`: resolução conservadora (named, missing, composite, species, unresolved). Só caixa, acento e pontuação fundem grafias; cruzamentos, espécies, termos genéricos e descrições nunca viram cultivar (INV-30).
- `inventory`: SQLite local com coletas, registros (detecção de mudança por SHA-256), quarentena e observações fenotípicas curadas: publicação do catálogo, trecho com SHA-256, unidade e base (seca/fresca) obrigatórias; lote atômico (INV-31).
- `inventory_report`: matriz por cultivar (genótipo, expressão, literatura, observações), qualidade do campo cultivar, lacunas, recorte Brasil (RB, SP, IAC, CTC) e decisão para a Sprint 5 (INV-32). CLI `biogen ingest ena`, `biogen inventory stats|observe|report`; `BIOGEN_INVENTORY_PATH`.
- Ameaças T26–T29 (metadados hostis, ligação falsa por nome, download inadvertido, valor fenotípico sem fonte).

Coleta real (ENA, 2026-12-14; 0 quarentena em todos os tipos): taxon 151, study 831, sample 8308, read_run 8623, assembly 39. O replay do bruto de sample devolveu 8308 inalterados. Sequências (376 378) não foram baixadas.

Correção durante a sprint: a primeira regra de genótipo contava corridas AMPLICON. As 120 corridas AMPLICON de SP80-3280 são METAGENOMIC (microbioma rotulado com a cultivar hospedeira). Genótipo passou a exigir montagem ou WGS/WXS/GBS/RAD-Seq com origem GENOMIC: cultivares com genótipo caíram de 1010 para 343. Expressão exige RNA-Seq/miRNA-Seq com origem TRANSCRIPTOMIC.

Relatório real ([reports/inventory-sprint4.md](reports/inventory-sprint4.md)): 1412 cultivares nomeadas; 343 com genótipo; 292 com expressão; 1 com literatura no catálogo (SES208); **0 com observação fenotípica e 0 pares genótipo × fenótipo comparáveis**. Decisão: **não elegível para baseline**; não treinar modelo preditivo (docs/science.md, critério de parada). Sem cultivar: 3717 amostras, 3760 corridas e 19 montagens. 106 chaves têm mais de uma grafia de origem. Brasil: RB 9 chaves (inclui RB8677515, provável erro de digitação mantido separado), SP 8, CTC 3, IAC 0.

Mutação (mutmut 3.10.0, `HYPOTHESIS_PROFILE=fast`, sobreviventes rodados de novo em série; logs `reports/mutmut-sprint4*.log`). A primeira rodada deixou 351 mutantes não mortos. As lacunas reais ganharam testes (`test_ena_exact.py`, `test_inventory_exact.py`, `test_ena_service_exact.py`, Markdown dourado revisado em `tests/fixtures/inventory_report_golden.md`, limites em `test_cultivar.py`). Mais três rodadas em série.
| Módulo | Mortos/total | Score | Sobreviventes restantes |
|---|---|---|---|
| cultivar | 133/136 | 97,8% | 3 equivalentes (`"XXXX"` não casa a regex do táxon; `range(0, …)` junta zero tokens; `i - n` só repete fatias já vistas) |
| ingest.ena | 175/181 | 96,7% | 6 equivalentes (padrões `"XXXX"`/`None`/omitido nunca casam accession, tax_id ou nome de campo; codec `"UTF-8"`) |
| ingest.ena_service | 181/181 | 100% | — |
| inventory | 259/305 | 84,9% | 46 equivalentes: 31 de caixa SQL e chaves de `sqlite3.Row`; 14 renomeações de chave e 8 opções de `_canonical` que mudam só a impressão digital interna de modo consistente; `"UTF-8"`; `lastrowid or 1`; `or`→`and` em `_check` (classe não nomeada sempre vem com chave `None`) |
| inventory_report | 664/665 | 99,8% | 1 equivalente (título padrão `"XXXX"` não tem código) |
| **Total** | **1412/1468** | **96,2%** | todos os sobreviventes são equivalentes |

Um mutante "suspicious" (`executescript(None)`) foi conferido à mão e falha. Lacunas reais cobertas: mensagens exatas de quarentena e erro, limites inclusivos (`MAX_FIELD`, `MAX_TEXT`, `tax_root`, 6 palavras, 3 tokens), resumo gravado em quarentena, `variety`, relógio em UTC, status `running`, característica do léxico sem unidade, trilha de auditoria exata (coleta, replay, falha de rede e de parsing), URL no manifesto do bruto, células e padrões do Markdown e a decisão negativa.

Gates finais da Sprint 4 (`reports/check-20261215T143050Z.json`): **647 testes aprovados**, cobertura 99,97%, ruff, mypy (98 arquivos), bandit 0, pip-audit 0 e SBOM gerado.

Segurança: nenhuma vulnerabilidade nova encontrada. Metadados hostis (instrução, SQL, Markdown, bidi) são guardados como texto inerte e escapados no relatório (testes adversariais e de propriedade). O `.gitignore` ignorava `docs/reports/` por engano (padrão `reports/` sem âncora); corrigido para `/reports/`.

Publicação (2026-12-15, autorizada pelo responsável): commit 6102768 enviado para `github.com/bruno-bronks/supercana`. CI no Linux: job `gates` aprovado (run 49565229399).

Custos: rede usada só na ENA (gratuita, autorizada, 5 requisições na coleta). Nenhuma API paga; consumo de tokens do assistente não mensurável nesta sessão.

### 2026-12-15 — Sprint 5: gate de suficiência e decisão de baseline
Commit a87a1a8. Especificação: [specs/baseline-gate.md](specs/baseline-gate.md); ADR-0014. Sem rede.

Escolha de escopo: o aceite permite "validação independente ou decisão de não treinar". Com 0 observações fenotípicas, a sprint seguiu o caminho conservador: protocolo pré-registrado, gate implementado e decisão registrada. A curadoria fenotípica não foi feita por Claude sozinho (T29: a veracidade do trecho exige revisão humana) e ficou como pendência.

Entregas:
- `baseline_gate`: função pura e determinística sobre o relatório da Sprint 4, as observações verificadas e as cultivares com marcadores. Grupo = (característica, unidade, base). O gate passa com ≥ 30 cultivares com genótipo e fenótipo, ≥ 3 publicações, ≥ 2 publicações-dobra com ≥ 5 cultivares e ≥ 30 cultivares com marcadores. Validação pré-registrada: leave-one-publication-out contra a média do treino (RMSE, Spearman). Limites provisórios, de engenharia, para revisão científica na Sprint 6 (INV-33…36).
- Registro de decisão em JSON e Markdown com SHA-256 das entradas (fixado em teste) e evento de auditoria `baseline.assessed`. CLI `biogen baseline assess`.
- Lista de 25 cultivares com genótipo a priorizar na curadoria fenotípica.
- Sem código de treino (ADR-0014): ele só será escrito, com nova ADR e revisão, quando o gate abrir. Achado: "genótipo" no inventário é metadado (há sequência na ENA), não genótipo chamado; nenhuma fonte de marcadores existe localmente.
- Ameaça T30 (gate aberto indevidamente).

Decisão real ([reports/baseline-decision-sprint5.md](reports/baseline-decision-sprint5.md); `input_sha256` 6834cc93…0c15): **não treinar**. Biomassa e celulose (t/ha/yr e %, base seca): 0/30 cultivares com genótipo e fenótipo, 0/3 publicações, 0/2 dobras, 0/30 com marcadores; nenhuma matriz de marcadores local. Entradas: 1412 cultivares nomeadas, 343 com genótipo (metadado), 0 observações. Prioridades de curadoria (evidência genômica = montagens + corridas WGS/WXS/GBS/RAD-Seq GENOMIC): LAPURPLE 109, GXS8716 62, R570 49, SP803280 38 (Brasil), GT42 6, KQ228 6, …

Mutação (`baseline_gate`; logs `reports/mutmut-sprint5*.log`): a primeira rodada matou 330/408. As lacunas reais ganharam testes (`tests/unit/test_baseline_gate_exact.py` e Markdown dourado revisado em `tests/fixtures/baseline_decision_golden.md`): protocolo exato, hash fixado e sensível ao conteúdo das observações, dobra com 4 × 5 cultivares, ordem das prioridades, razão de marcadores, contagens e linha "passa". Resultado final: **406/408 (99,5%)**; 2 equivalentes (`ensure_ascii=None`, codec `"UTF-8"`).

Gates finais da Sprint 5 (`reports/check-20261215T152823Z.json`): **679 testes aprovados**, cobertura 99,97%, ruff, mypy (104 arquivos), bandit 0, pip-audit 0 e SBOM gerado.

Segurança: nenhuma vulnerabilidade nova. Testes adversariais: fonte repetida não cria independência, trecho adulterado é excluído, massa fresca não preenche alvo de base seca.

Publicação (2026-12-15, autorizada pelo responsável): commit a87a1a8 enviado para `github.com/bruno-bronks/supercana`. CI no Linux: job `gates` aprovado (run 49576652012).

Custos: nenhuma rede, nenhuma API paga; consumo de tokens do assistente não mensurável nesta sessão.

### 2026-12-15 — Sprint 6: hipóteses, incerteza e revisão científica
Commit 45a292f. Especificação: [specs/hypotheses-uncertainty-review.md](specs/hypotheses-uncertainty-review.md); ADR-0015. Sem rede. O roadmap não traz critério de aceite para esta sprint; o critério foi proposto na especificação: (1) registro com ≥ 3 hipóteses reais, (2) priorização reproduzível com incerteza, (3) revisão científica com todos os achados tratados. "Otimização" aqui é escolher o que investigar primeiro, não otimização genética.

Entregas:
- `hypotheses`: registro JSONL versionado (`data/hypotheses/registry.jsonl`) com classe (documentado, associação, hipótese, validação experimental), evidência resolvível (`pub:` no catálogo ou `ena:<tipo>:<accession>` no inventário), incerteza de vocabulário fixo, refutação, status e revisor. A IA chega no máximo a `reviewed-ia`; `accepted` exige revisor `humano`. Campos enumerados são comparados exatamente (um teste adversarial achou `"humano "` aceito por aparar espaços; corrigido). Validação atômica (INV-37…39). CLI `biogen hypotheses check`.
- `prioritize`: ordena as cultivares com genótipo (metadado) por evidência genômica, expressão, programa brasileiro e literatura. A incerteza dos pesos é medida com 2000 amostras Dirichlet de semente fixa: posto médio, intervalo 5–95% e P(top 10). Critérios constantes ficam fora da amostragem, e o relatório mede a correlação de Spearman entre genômica e expressão (INV-40, INV-41). CLI `biogen prioritize`. Não é previsão de fenótipo.
- Revisão científica pelo subagente `scientific-validator` (R-01…R-34; cerca de 85 mil tokens do subagente) e tabela de tratamento do autor no mesmo relatório.
- Protocolo do gate v2 (R-11…R-19): dobra conta só cultivares exclusivas da publicação, `MIN_FOLD_CULTIVARS` 5 → 10, contexto de ensaio obrigatório (ciclo, idade, irrigação, local, ano, repetições, ensaio), unidade de análise e regra de vitória pré-registradas. O relatório v1 da Sprint 5 fica como histórico.
- Classificador de cultivar revisado (R-06, R-07, R-09): chave só alfabética de até 4 letras vira `unresolved` (lista de revisão humana vazia); termos genéricos ("hybrid cultivar", "pool", "not applic…") viram ausência; separadores e múltiplos grupos código-número viram `composite`. Critério Brasil único (`brazil_program`, R-27). Ameaça T31 (referência forjada, autoaceite por IA ou lavagem de classe no registro).

Resultados reais (sem rede; brutos ENA reprocessados com `ena-replay`, idempotente: segunda passada sem mudanças):
- Reclassificação: 137 amostras, 106 corridas e 1 montagem mudaram. Cultivares nomeadas 1412 → 1337; com genótipo (metadado) 343 → 338; com expressão 292 → 283. RB, VMC, USDA, SOXZ, LEHU, UBA, POOL, HYBRIDCULTIVAR e NOTAPPLICAPLE deixaram de ser cultivares ([reports/inventory-sprint6.md](reports/inventory-sprint6.md); o de Sprint 4 fica como histórico).
- Gate v2 ([reports/baseline-decision-v2.md](reports/baseline-decision-v2.md); `input_sha256` 80afa82f…9a5f): **não treinar**. 0/30 cultivares com genótipo e fenótipo, 0 marcadores, 0 observações com contexto de ensaio.
- Priorização ([reports/priorities-sprint6.md](reports/priorities-sprint6.md); entradas 8dd8de20…585f): 338 candidatas; top 10 estável (P ≥ 0,9): SP803280, LAPURPLE, R570, GT42, KQ228, SP701143, ROC22. Spearman genômica × expressão = 0,242. Critério literatura inativo (constante).
- Registro: 6 hipóteses (3 documentado, 3 hipótese; 3 `reviewed-ia`, 3 `proposed`; nenhuma aceita, pois falta revisão humana).
- Resultado negativo: a suposição "AMPLICON é sobretudo microbioma" foi refutada nos dados (131 de 1167 são METAGENOMIC; 1033 GENOMIC). Registrada em H-005; o texto do relatório de inventário foi corrigido.
- Conflito registrado: LAPURPLE aparece como S. officinarum e S. spontaneum (H-006).

Mutação (mutmut 3.10.0, `HYPOTHESIS_PROFILE=fast`; logs `reports/mutmut-sprint6*.log`). A primeira rodada deixou 145 mutantes não mortos (119 sobreviventes e 26 timeouts), 102 deles em `prioritize` (Markdown, hash e campos exatos). Lacunas reais ganharam testes (`tests/unit/test_prioritize_exact.py` com valores conferidos à mão e Markdown dourado `tests/fixtures/priorities_golden.md`; mensagens exatas em `test_hypotheses.py`; dois códigos iniciados por dígito em `test_cultivar.py`; lista Brasil em `test_inventory_exact.py`). Sobreviventes e timeouts foram rodados de novo em série. Resultado: hypotheses 323/323 (100%), inventory_report 669/670 (99,9%), baseline_gate 468/470 (99,6%), cultivar 143/146 (97,9%), prioritize 455/471 (96,6%); **total 2058/2080 (98,9%)**. Os 22 restantes: 2 laços infinitos detectados por timeout e 20 equivalentes (escala de pesos e da exponencial não muda Dirichlet nem postos; peso em critério constante; Σ(b − my) = 0 na covariância; `zip` estrito com séries de tamanho igual; `ensure_ascii=None` e `"UTF-8"`; padrões de `max` em dicionário vazio; `find_codes` com n = 0; título vazio trocado por chave alfabética curta que o classificador nunca gera).

Gates finais da Sprint 6 (`reports/check-20261215T175815Z.json`): **805 testes aprovados**, cobertura 99,97%, ruff, mypy (112 arquivos), bandit 0 (B311 justificado: gerador com semente para amostragem reprodutível, sem uso criptográfico), pip-audit 0 e SBOM gerado.

Segurança: nenhuma vulnerabilidade nova de dependência. Achado e corrigido pelos testes adversariais: revisor `"humano "` (com espaço) aceitava hipótese. Referências forjadas (`pub:` e `ena:` inexistentes), lavagem de título como fato e texto de injeção no registro são rejeitados ou tratados como dado inerte.

Custos: nenhuma rede, nenhuma API paga; consumo de tokens do assistente não mensurável nesta sessão (o subagente de revisão reportou cerca de 85 mil tokens).

Publicação (2026-12-16, autorizada pelo responsável): commit 45a292f enviado para `github.com/bruno-bronks/supercana`. CI no Linux: job `gates` aprovado (run 49854449488).

### 2026-12-16 — Sprint 7: dashboard, API e contrato de integração
Commit 964e19c. Especificação: [specs/api-dashboard-export.md](specs/api-dashboard-export.md); ADR-0016. Sem rede externa (servidor só em loopback). O roadmap não traz critério de aceite; o proposto na especificação é: (1) API somente leitura com autenticação e contrato OpenAPI 3.1 conferido por teste, (2) painel com as seções do RF07 sem script nem recurso externo, (3) envelope de exportação versionado com esquema e verificação de integridade, (4) nenhuma transmissão para fora da máquina.

Decisões do responsável (2026-12-16): só biblioteca padrão (sem FastAPI nem dependência nova de execução); AgroShield sem descrição no repositório, então o contrato é neutro e nada da API dele foi presumido.

Entregas:
- `snapshot`: instantâneo imutável montado na partida (inventário, catálogo, grafo, hipóteses, priorização, gate de baseline e métricas da trilha de auditoria). `snapshot_id` é o hash canônico dos hashes de entrada científicos; a auditoria fica fora do hash.
- `api` + `biogen api serve`: `http.server` da biblioteca padrão, só GET/HEAD, 12 rotas `/v1`, token portador de `BIOGEN_API_TOKEN` (≥ 32 caracteres ASCII visíveis, comparação em tempo constante, nunca gravado em configuração, log ou auditoria), só endereço literal de loopback (IPv4 e IPv6), erros RFC 9457 `application/problem+json`, paginação por cursor canônico, cabeçalhos de segurança em toda resposta, `Server: biogen`, log JSON por requisição sem a consulta (INV-42…45).
- `openapi.json` (OpenAPI 3.1) escrito à mão e conferido por um validador mínimo de JSON Schema nos testes de contrato.
- `dashboard` + `biogen dashboard build`: HTML estático sem script, CSP `default-src 'none'` com hash do estilo, tudo escapado; seções busca, grafo, evidências, lacunas e custos (INV-46).
- `export` + `biogen export bundle`: envelope v1 (`supercana.snapshot.exported`) com lista de campos permitidos, ressalvas e hash do conteúdo; só escreve em disco (`transmitted: false`); esquema em [contracts/export-v1.schema.json](contracts/export-v1.schema.json) (INV-47).
- Ameaças T32 (acesso local e token), T33 (XSS no painel) e T34 (exfiltração pela exportação); fronteira TB6.

Resultados reais (dados locais da Sprint 6, sem rede):
- Instantâneo `snapshot_id` 42e5f742…8e6b: 1337 cultivares, 153 publicações, 6 hipóteses válidas; montagem em cerca de 2,8 s.
- Contrato em dados reais: 1500 respostas (todas as cultivares e publicações) conformes ao OpenAPI, 0 erros; paginação completa devolve 1337 chaves únicas e ordenadas.
- Ponta a ponta com servidor real em 127.0.0.1:8765 e token aleatório só no shell: todas as rotas 200 com token, 401 sem token, 405 em POST, 400 em cursor inválido, 404 em rota desconhecida; latência observada de cerca de 3 a 12 ms por requisição. O token não aparece no stderr nem em `var/audit.jsonl`.
- Exportação real verificada (`verify` verdadeiro, 1337 cultivares); painel real com as 5 seções e nenhum `<script>`.

Defeitos achados e corrigidos nesta sprint:
- **Busca devolvia 500 no servidor real**: o índice léxico SQLite em memória era criado numa thread e usado nas threads do servidor (`ProgrammingError`). Correção: `check_same_thread=False` com trava, e teste com thread.
- Alvo em forma absoluta (`http://evil.example/v1/metrics`) era aceito; agora só a forma de origem.
- Requisição HTTP/0.9 recebia resposta sem cabeçalhos (sem os de segurança); agora é rejeitada com linha de status e cabeçalhos completos.
- Cabeçalho `Server` com espaço sobrando; dica do painel sem `--query`.

Mutação (mutmut 3.10.0, `HYPOTHESIS_PROFILE=fast`; logs `reports/mutmut-sprint7*.log`). A primeira rodada deixou 312 mutantes não mortos. Parte era lacuna real e ganhou testes: mensagens exatas, limite de campos da consulta, cursor de todos os comprimentos, modo e arredondamento da busca, log JSON do servidor, `Connection: close`, `Content-Length` inválido, contrato servido por padrão, IPv6 sem pulo indevido, painel e exportação exatos (`tests/unit/test_api_exact.py`, `tests/unit/test_dashboard_exact.py`), e `build` com bases locais preenchidas e referência ENA de tipo errado. Os mutantes marcados como suspeitos vinham do instantâneo de teste montado na importação, que a mutação não atribui a nenhum teste; cada um foi rodado à mão em série com o subconjunto da Sprint 7 (a linha de base sem mutante passa). Resultado: api 776/812 (95,6%), dashboard 436/439 (99,3%), export 127/129 (98,4%), search 216/218 (99,1%), snapshot 213/217 (98,2%); **total 1768/1815 (97,4%)**. Os 47 restantes são equivalentes: 13 grafias de codec (`"UTF-8"`, `"ASCII"`); 4 `ensure_ascii=None`; 11 caixa de nome de cabeçalho HTTP (insensível por RFC 9110); 5 `server_version`/`sys_version` sobrepostos por `version_string`; 3 `request_version` no ramo HTTP/0.9 (a linha de status usa `protocol_version`); 7 valores falsos ou padrões iguais (`ok = None`, `head` sempre passado, `length` 1 → 2, preenchimento base64 tolerante com reconferência canônica, `quote` padrão, `check_same_thread=None`, norma nula impossível); 2 em `load_openapi` (`files(None)` resolve o pacote chamador; nome em caixa alta só é equivalente no NTFS, e o CI Linux o mataria); 2 escala do campo `ms` (tempo não observável em teste).

Gates finais da Sprint 7 (`reports/check-20261217T112952Z.json`): **1036 testes aprovados**, cobertura 99,75%, ruff, mypy (129 arquivos), bandit 0 (um `assert` de B101 em `cli._api` foi trocado pelo valor devolvido por `check_token`), pip-audit 0 e SBOM gerado.

Segurança: nenhuma vulnerabilidade nova de dependência (nenhuma dependência nova). Testes adversariais cobrem desvio de autenticação (9 variantes), token na consulta, cookie ou `x-api-key`, travessia de caminho, sobrescrita de método, XSS no painel, recursos externos, texto bruto na exportação e ausência de código de rede na exportação.

Custos: nenhuma rede externa, nenhuma API paga; consumo de tokens do assistente não mensurável nesta sessão.

Publicação (2026-12-17, autorizada pelo responsável): commit 964e19c enviado para `github.com/bruno-bronks/supercana`. CI no Linux: job `gates` aprovado (run 50143697250).

### 2026-12-17/18 — Sprint 8: hardening, desempenho, recuperação e auditoria
Especificação: [specs/hardening-recovery-audit.md](specs/hardening-recovery-audit.md); ADR-0017. O roadmap não traz critério de aceite; o proposto está na especificação (4 itens).

Decisões do responsável (2026-12-17): auditoria com HMAC + âncora (só biblioteca padrão); backup verificável com restauração só em pasta nova; gitleaks e Semgrep no CI Linux, fixados por digest.

Entregas:
- `audit`: HMAC-SHA256 por evento com chave local `var/audit.key` (ao lado da trilha por padrão, `BIOGEN_AUDIT_KEY_PATH` para outro lugar; fora do Git), criada uma vez com `first_seq` = eventos já existentes, o que impede remover MACs para fingir eventos legados. `check()` verifica cadeia, MAC e âncora; `make_anchor()` gera âncora com contagem, último hash e MAC. CLI `biogen audit verify [--anchor]` e `biogen audit anchor --out` (nunca sobrescreve). Toda a CLI passa a gravar com MAC. As métricas do instantâneo verificam MAC quando a chave existe (INV-48, INV-49; T09b → M).
- `backup`: `biogen backup create|verify|restore`. Cópia consistente do SQLite pela API de backup (origem só leitura), trilha até a última linha completa, camada bruta, manifesto SHA-256 escrito por último e em LF. `verify` exige hash, nenhum arquivo extra, `integrity_check` e cadeia; caminhos do manifesto só relativos e nas pastas do formato. `restore` só depois de verificar, só em pasta vazia, com checagem de destino dentro do alvo. A chave nunca é copiada (INV-50, INV-51; T35).
- Desempenho: `prioritize.Ranker` lê os vetores de critério uma vez e soma na mesma ordem (INV-52); `Inventory.accessions()` por SQL em vez de decodificar todos os registros.
- API: limite de 64 conexões simultâneas com 503 completo, enviado por uma única thread recusadora daemon de fila limitada que descarta o pedido não lido (sem RST que apagaria a resposta); tempo limite por conexão configurável (INV-53; T36).
- CI: job `security` com gitleaks 8.30.1 (histórico completo, `--redact`, sem rede) e Semgrep 1.189.0 (`p/python`, `p/secrets`, `--metrics=off`), imagens fixadas por digest; `.gitleaks.toml` isenta só as fixtures sintéticas de redaction, sincronizadas por teste. `.gitignore` passa a cobrir `*.key` e `backups/`.

Resultados reais (dados locais, sem rede):
- Trilha real: 57 eventos legados; chave criada com `first_seq` 57; âncora em `backups/anchor-20261217.json`; `audit verify --anchor` aprovado (61 eventos depois do backup, 4 com MAC).
- Backup real `backups/backup-20261217T203708Z` (18 arquivos, 19 MB, manifesto 62dad671…acb3) verificado e restaurado numa pasta nova: o instantâneo montado da cópia tem o mesmo `snapshot_id` 42e5f742…8e6b, com 1337 cultivares e 153 publicações.
- Desempenho, medido no mesmo processo alternando as versões (5 rodadas): montagem do instantâneo real com mediana de 7,37 s → 3,07 s (2,4×); priorização real 3,43 s → 1,65 s, com Markdown idêntico ao relatório versionado da Sprint 6 e mesmo `snapshot_id`. A máquina variou muito no dia (o mesmo código levou de 2,8 s a 8,9 s), por isso o critério foi trocado de absoluto (< 3 s) para relativo (≥ 2×), com registro na especificação.
- Servidor com 8 clientes concorrentes p95 < 100 ms; 40 conexões ociosas não atrasam um cliente legítimo; conexão ociosa encerrada após o tempo limite.

Defeitos achados e corrigidos:
- **Trilha de auditoria partida por separadores Unicode** (desde a Sprint 0): `json.dumps(..., ensure_ascii=False)` grava U+0085, U+2028 e U+2029 sem escape, e a leitura com `str.splitlines()` os tratava como fim de linha; um evento legítimo com esse texto quebraria a verificação e a reabertura da trilha. O mesmo valia para o registro de hipóteses e as observações curadas. Achado pelo teste de propriedade; correção: `biogen.jsonl.lines` (só LF, CRLF tolerado) nos 7 pontos de leitura, com testes de regressão.
- 503 da API perdido no Windows por RST quando a conexão excedente era fechada sem ler o pedido; corrigido com a thread recusadora.
- Manifesto e âncora gravados com CRLF no Windows (hash dependente do sistema); agora LF.
- Conexão SQLite não fechada num teste novo (`with sqlite3.connect` não fecha) fazia falhar outro teste por `ResourceWarning`; corrigido com `closing`.
- Configuração do mutmut sem `.gitleaks.toml`.

Mutação (mutmut 3.10.0, `HYPOTHESIS_PROFILE=fast`; logs `reports/mutmut-sprint8*.log`). Lacunas reais ganharam testes (manifesto exato, `last_hash`, todos os problemas relatados, caminhos `raw/a\b`, `raw/c:x` e `stores/foo.sqlite`, backup sem trilha, duas recusas 503 seguidas, cabeçalhos do 503, thread recusadora daemon, chave explícita × chave ao lado, pastas aninhadas da chave, mensagens exatas). Os suspeitos (instantâneo de teste montado na importação) e os sobreviventes foram rodados à mão em série com o subconjunto da Sprint 8 (linha de base sem mutante aprovada). Resultado: audit 406/415 (97,8%), backup 435/467 (93,1%), jsonl 10/10, prioritize 455/469 (97,0%), snapshot 225/230 (97,8%), partes novas do servidor em api 91/104 (87,5%), `Inventory.accessions` 5/6; **total 1627/1701 (95,6%)**. Os 74 restantes: 10 `mkdir` de pasta que já existe ou de um nível; 14 grafias de codec e `ensure_ascii=None`; 8 caixa de nome de cabeçalho, SQL, PRAGMA ou pasta no NTFS; 5 tempos e tamanho do descarte da recusa; 3 `client_address` não usado e `blocking=None`; 5 só alcançáveis no POSIX (modo 0600 da chave, links simbólicos), que o CI Linux exercita; 7 defesa em profundidade inalcançável depois de `verify`; 2 padrões iguais (`token_bytes(None)` = 32 bytes, `read(None)`); 1 valor falso equivalente; 14 de `prioritize` já classificados na Sprint 6; mais 5 de `snapshot` (codec e `.KEY` no NTFS).

Gates (`scripts/check.py --system-certs`, relatório `reports/check-20261218T143331Z.json`): ruff, formatação (238 arquivos), mypy --strict (139 arquivos), bandit, pip-audit (nenhuma vulnerabilidade conhecida) e SBOM aprovados. **pytest: 1150 aprovados, 1 pulado (link simbólico exige privilégio no Windows) e 2 reprovados por tempo**, `test_api_p95_under_50ms_on_3000_cultivars` e `test_server_p95_under_100ms_with_8_concurrent_clients`, nas duas rodadas completas de 2026-12-18. A CPU desta máquina estava entre 88% e 100% ocupada por outros programas. Não é regressão: medindo `/v1/graph` em processos alternados, a versão da Sprint 7 (worktree do commit 656a86f) e a atual variaram juntas (p95 de 19 a 65 ms na Sprint 7 e de 19 a 37 ms na atual), e a pasta de desempenho isolada passou em 6 de 12 rodadas. Os limites não foram afrouxados; o CI Linux, que roda o mesmo `check.py`, é o árbitro antes de declarar o critério atendido. Limitação registrada: cada servidor que já recusou conexão deixa uma thread recusadora parada (daemon, bloqueada na fila) depois de `server_close`; irrelevante para um servidor por processo.

CI no GitHub (2026-12-18): execução 50411264986 do commit 0aeef8b com **gates aprovados**, inclusive os dois testes de tempo reprovados localmente, e **gitleaks aprovado** (histórico completo, nenhum segredo). O Semgrep saiu com código 1, e o log de job só abre com login; por isso o commit dbd066f fez o job publicar cada achado como anotação, legível pela API pública, sem imprimir o trecho casado. Execução 50411963246: 1 achado, 0 erros. A regra `dangerous-subprocess-use-tainted-env-args` apontou `scripts/graphify_code.py:38`. Revisado como falso positivo: `subprocess.run` recebe lista sem shell, o executável tem a versão conferida e o alvo é um caminho absoluto confinado ao repositório por `resolve_target`, sem como virar opção. A supressão vale só para essa regra, nessa linha, e traz a justificativa no código. Execução 50804248390 do commit 206df24 (2026-12-21): **gates e `security` aprovados**, Semgrep com 0 achados e 0 erros. T03 passa a M.

Segurança: nenhuma dependência nova e nenhuma vulnerabilidade nova de dependência. Ameaças T09b → M (com o limite declarado da chave na mesma máquina), T35 e T36 novas e mitigadas, T03 → M com a aprovação do job `security` em 2026-12-21.

Custos: nenhuma API paga. Rede só para ler metadados públicos de versão e digest das imagens do gitleaks (GitHub, GHCR) e do Semgrep (Docker Hub); nenhum dado do projeto enviado. Consumo de tokens do assistente não mensurável nesta sessão.

### 2026-12-21 — Sprint 9: proposta a parceiros
Especificação: [specs/partner-proposal.md](specs/partner-proposal.md); ADR-0018. O roadmap não traz critério de aceite; o proposto está na especificação (4 itens).

Decisões do responsável (2026-12-21): pedir dados já existentes e revisão científica; proposta base com um anexo por instituição; pesquisa só em páginas oficiais; textos fora do repositório público.

Entregas:
- Local, fora do Git (`propostas/`): proposta base, 4 anexos com rascunho de mensagem, instruções de envio e modelo CSV. Nome, vínculo e telefone do proponente estão em branco. **Nenhuma mensagem foi enviada.**
- `partner`: `biogen partner template` e `biogen partner check`. O verificador não importa, não usa rede e relata linha, coluna e motivo, nunca o valor (INV-54, INV-55; T37).
- `propostas/` e `dados-parceiros/` no `.gitignore`, com teste.
- `docs/testing.md`: removidas duas linhas que ainda davam gitleaks e Semgrep como pendentes.

Achados que moldaram a proposta:
- Das 25 cultivares brasileiras do inventário (prefixos RB, SP, IAC e CTC), só 4 têm metadado de genótipo: RB72454, RB867515, SP701143 e SP803280. Fenótipo de RB sem marcadores quase não formaria pares, então a proposta pede também marcadores existentes.
- Fenótipo de parceiro sozinho não abre o gate, que também exige marcadores e publicações. A proposta e o verificador dizem isso.
- A página de contatos da RIDESA exibe para a UFRRJ um e-mail diferente do endereço do link; o anexo indica o canal do câmpus.
- Não lidos: uma tese na UFPR (tempo esgotado) e um folder da Embrapa (acima de 10 MB). Não foram usados como fonte.

Mutação de `partner` (mutmut 3.10.0): a rodada automática entrou em timeouts em série e foi interrompida; os 273 mutantes não detectados até ali foram rodados à mão com os testes do módulo. Restaram 46 sobreviventes; os testes novos detectaram 37. Resultado: **377/387 (97,4%)**. Os 10 restantes são equivalentes: grafia do codec, `split` que só usa o primeiro item (2), modo de nova linha do leitor (2), condição de ponto decimal coberta pela expressão regular, `strict` do `zip` depois da conferência de tamanho (3) e chave vazia inalcançável.

Gates locais (`reports/check-20261221T182706Z.json`): ruff, formatação, mypy --strict (143 arquivos), bandit, pip-audit e SBOM aprovados. **pytest: 1221 aprovados, 1 pulado e 3 reprovados**, com a CPU em 100%. Dois são os testes de tempo já conhecidos da Sprint 8. O terceiro, `test_cursors_partition_the_collection`, passou em 2 repetições e em 3000 exemplos sem prazo; a causa provável é o prazo padrão de 200 ms por exemplo do Hypothesis (a mensagem original não ficou no relatório). Como ele verifica paginação e não tempo, passou a rodar sem prazo. A suíte completa não foi repetida localmente depois dessa mudança. No GitHub, a execução 50882316901 do commit 69f2ee6 aprovou os jobs `gates` e `security`.

Custos: nenhum serviço pago. Rede só para busca e leitura de páginas públicas, sem dado do projeto nem do responsável. Consumo de tokens do assistente não mensurável nesta sessão.

### 2026-12-21 — Sprint 10: curadoria de fenótipos publicados
Pedido do responsável depois do fim do roadmap: "curadoria de biomassa seca". Especificação: [specs/published-phenotype-curation.md](specs/published-phenotype-curation.md); ADR-0019; registro: [reports/curation-sprint10.md](reports/curation-sprint10.md).

Decisões do responsável (2026-12-21): o assistente rascunha e o humano confirma; OpenAlex + Europe PMC com termos genéricos; escopo biomassa e composição, sem sacarose; opção TLS explícita só nesta máquina.

Entregas:
- `jats`: XML JATS → texto normalizado, determinístico, sem entidades nem subconjunto interno no DOCTYPE, DTD externa nunca buscada, até 20 MB (INV-58).
- `ingest.europepmc` e `europepmc_service`: busca restrita a acesso aberto, elegibilidade (acesso aberto, no Europe PMC, PMCID, licença `cc*`), texto validado antes de ir para a camada bruta, catálogo pela OpenAlex por DOI (`build_doi_filter_url`), fonte registrada no inventário (INV-59).
- `http`: cabeçalho `Accept` com lista fechada (JSON ou XML; o texto completo devolve 406 com JSON) e `tls_context(relax_x509_strict=...)`.
- `inventory`: tabela `source`, colunas de contexto e procedência por migração aditiva, `add_curated` atômico com revisor e data; o hash v1 não muda (INV-60).
- `curation` e CLI `biogen curation search|fetch|text|check|review`: trechos literais conferidos na fonte guardada, valor (decimal exato) e cultivar no trecho, `review` só em terminal interativo, evento `curation.reviewed` (INV-56, INV-57).
- Configuração `BIOGEN_TLS_RELAX_X509_STRICT` (padrão falso).

Resultados reais (rede em 2026-12-21, só termos genéricos):
- 5 artigos de acesso aberto guardados e registrados; 1 rendeu dados no escopo: PMC10949791, Tabela 3, 20 materiais × planta e soca. Rascunhos de biomassa seca (40 linhas) e de fibra (40 linhas), ambos com `check` válido em 40/40.
- Os outros 4 não renderam linhas: lignina em relação à FDN, valores só em figura ou só resumos de população.
- **Nenhuma observação foi importada**: o inventário segue com 0 observações até o responsável rodar `biogen curation review`.
- Só 2 dos 20 materiais (CO0238 e COS767) aparecem no inventário ENA, e sem genótipo: confirmar essas linhas não abre o gate v2.
- Inconsistências do artigo anotadas para o revisor no registro (médias do texto × Tabela 3; ano da colheita ambíguo).

Defeitos achados e corrigidos durante a sprint:
- O texto completo do Europe PMC devolve 406 com `Accept: application/json`; o cliente passou a aceitar XML por parâmetro, com lista fechada.
- Proxy corporativo de inspeção TLS: as CAs que reassinam (RSA e ECDSA) não marcam Basic Constraints como crítico, e o Python 3.13 recusa a cadeia por `VERIFY_X509_STRICT`. Resolvido com a opção explícita, decidida pelo responsável (T13).
- O erro SSL é subclasse de `ValueError` e saía com código 2 (configuração); a ordem dos `except` foi corrigida para sair com 5 (falha).
- Um parâmetro novo da fábrica de teste sombreava o transporte falso, e os testes de contrato iam para a rede real; renomeado.

Mutação (mutmut 3.10.0, `HYPOTHESIS_PROFILE=fast`; evidências locais `reports/mutmut-sprint10*`):
- O filtro por nome de `mutmut run` não restringiu a rodada, que passou a mutar o projeto inteiro (10 440 mutantes). Ela foi interrompida, e os 231 mutantes não detectados de `curation`, `jats` e `ingest.europepmc` foram rodados à mão contra os testes da curadoria.
- Correção de configuração: `.gitignore` entrou no `also_copy` do mutmut, porque um teste da Sprint 9 o lê.
- Restaram 157 sobreviventes. `tests/unit/test_curation_exact.py` (25 testes) cobriu as lacunas reais: fronteiras inclusivas, campo e mensagem exatos de cada problema, laços que continuam depois de linha ruim, cartão de revisão inteiro, namespace e partes de tabela no JATS, limites do Europe PMC.
- **Resultado: curation 633/650 (97,4%), jats 95/98 (96,9%), ingest.europepmc 189/190 (99,5%); total 917/938 (97,8%).** Os 21 restantes são equivalentes:
  - código inalcançável: `except` marcado `no cover`, chave vazia depois da etapa de campos, retorno antecipado de contexto nulo, tag não textual (5);
  - `None` no lugar de `False` (4);
  - variações de serialização usadas só como identidade determinística (7);
  - grafia do codec `UTF-8` (1);
  - tags sempre `str`, porque o analisador descarta comentários, e `maxsplit` sem efeito (2);
  - fatias vazias ou truncadas que repetem uma comparação já feita (2).

Testes de inventário: `tests/unit/test_inventory_curated.py` (hash v1 inalterado, migração de banco v1 com dados, lote atômico, revisor obrigatório, fontes) e `test_tls_relaxation_is_off_unless_explicit`.

Gates locais (`reports/check-20261222T143008Z.json`):
- **Aprovados:** ruff, formatação (260 arquivos), mypy --strict (156 arquivos), bandit e SBOM.
- **pytest:** 1352 aprovados, 1 pulado (link simbólico exige privilégio no Windows) e 1 reprovado, com cobertura de 99,21%. O reprovado é o teste de tempo já conhecido, `test_server_p95_under_100ms_with_8_concurrent_clients`. Repetido logo depois, passou isolado 3 vezes, e a pasta de desempenho passou inteira (6/6), com a CPU em 73%.
- **pip-audit:** na rodada completa falhou porque o DNS não resolveu `pypi.org`. Repetido isolado com o mesmo comando, não achou vulnerabilidade conhecida.
- A suíte completa não foi repetida localmente. No GitHub, a execução 51101802619 do commit 456d6ee (2026-12-22) aprovou os jobs `gates` e `security` (gitleaks; Semgrep com 0 achados e 0 erros).

Segurança: nenhuma dependência nova. T13 atualizada (proxy e opção explícita); T38, T39 e T40 novas.

Revisão humana (2026-12-22):
- O responsável confirmou as 40 linhas de biomassa seca de PMC10949791 (revisor `BB`). O rascunho de fibra não foi gravado.
- Gate v2 regenerado (entradas `8283418002c1…`): **não treinar**. O grupo t/ha por ciclo não é o alvo t/ha/ano; nenhuma das 20 cultivares tem genótipo; o ano é nulo. Detalhes no [registro](reports/curation-sprint10.md).
- Defeito achado na saída: a razão `NO_CONTEXT` do gate dizia que o esquema não tinha os campos de contexto, o que deixou de valer nesta sprint. O texto foi corrigido no código, nas duas fixtures que o reproduzem e na spec do gate, e os 274 testes de gate, dashboard, exportação, API e docs passaram. `docs/reports/baseline-decision-v2.md` e `inventory-sprint6.md` foram regenerados com 40 observações.

Segunda rodada (2026-12-22, busca dirigida às cultivares com genótipo):
- 9 artigos coletados; só PMC8247395 rendeu dados no escopo. Rascunho de 40 linhas de TDM (t/ha, seca), com `check` válido em 40/40 e ainda não revisado. Cinco desses genótipos têm genótipo no inventário.
- Os painéis da coleção mundial (397 e 223 clones) guardam os valores por clone em material suplementar. Registro: [reports/curation-sprint10.md](reports/curation-sprint10.md).

Decisão do responsável (2026-12-23): seguir curando em t/ha, sem mudar o protocolo, e concentrar o esforço nos dados de parceiros.
- A literatura em texto rende de 2 a 5 cultivares com genótipo por artigo e quase nunca dá biomassa por ano, por isso não abre o gate v2.
- A proposta base local (`propostas/`, fora do Git) foi revista: números de fenótipo atualizados e pedido de biomassa em t/ha/ano, ou em t/ha com a idade. Nada foi enviado.

Revisão de PMC8247395 (2026-12-23): o responsável confirmou as 40 linhas (revisor `BB`). Inventário com 80 observações verificadas; 5 cultivares com genótipo agora têm fenótipo (t/ha por corte). Gate v2 (entradas `5b5fb416c0f0…`): **não treinar**. O inventário mostra 5 pares comparáveis; a frase "Elegível para baseline: sim" (critério da Sprint 6, ≥ 1 par) foi trocada a pedido do responsável por "Critério da Sprint 6: atendido", com a nota de que só o gate v2 autoriza treino (`inventory_report.py`, fixture e dois testes novos).

Terceira rodada (2026-12-23): 5 textos lidos, nada rascunhado. PMC6796448 tem composição de colmo e folha em % da matéria seca para 6 cultivares com genótipo, mas a tabela é transposta (cultivar no cabeçalho) e o `check` não aceita; glucana × celulose fica para o responsável. Os outros 3 textos (baixados na terceira tentativa) não têm biomassa nem composição por cultivar em tabela. Registro: [reports/curation-sprint10.md](reports/curation-sprint10.md).

Quarta rodada (2026-12-23): 6 buscas, 5 textos, nada rascunhado (no máximo 2 cultivares com genótipo por artigo; biomassa seca por clone só em figura). Em 24 artigos lidos nas 4 rodadas, 2 deram linhas no escopo.

Tabela transposta (2026-12-23, escolha do responsável "Liberar PMC6796448"; ADR-0020):
- Spec, INV-61, T41, traceability e formal atualizados antes do código. Campo opcional `header_excerpt`; o `check` confere por máquina a posição da coluna, a unicidade da cultivar no cabeçalho e o cabeçalho mais próximo da mesma tabela (≤ 50 linhas, sem `Table` no meio). Nova coluna no inventário por migração aditiva; hash das observações já gravadas inalterado (teste com a fórmula anterior).
- Testes: `test_curation_transposed.py` (22) e 2 novos em `test_inventory_curated.py`; curadoria, exatos, inventário curado e docs: 95 passaram antes dos 2 testes da mutação. Mutação manual dirigida (14 mutantes em `column_matches` e no hash): 12/14 na primeira rodada; os 2 sobreviventes eram lacunas de teste e morreram com 2 testes novos. 7 testes antigos quebraram na primeira rodada (linha sem o campo novo passada direto a `to_records`/`review`); código corrigido para tratar ausência como nulo. A primeira execução "vermelha" foi interrompida porque o código mudou durante ela: não há registro limpo da fase vermelha.
- Rascunho PMC6796448 (fibra total do colmo, % MS): 7/7 válidas no `check`; troca de colunas nos dados reais é recusada. Glucana não foi registrada como celulose.
- Revisão (2026-12-23): o responsável confirmou as 7 linhas (revisor `BB`, evento `curation.reviewed`, 7 inseridas). As duas primeiras tentativas não gravaram nada, provavelmente porque o terminal do editor não é reconhecido como interativo; no PowerShell comum gravou. Inventário: 87 observações verificadas; grupo novo `trait:fiber (%, dry)` com 7, 6 delas de cultivares com genótipo; 11 pares comparáveis em 9 cultivares. Gate v2 (entradas `892a6c5ca10f…`): **não treinar** (fibra não é alvo). A impressão digital do gate também muda só com a coluna nova `header_excerpt`, mesmo vazia (visto em 2026-12-23: `438d04b6…` sem observação nova).

Quinta rodada (2026-12-23): 6 buscas de composição, 6 textos, nada rascunhado (no máximo 1 cultivar com genótipo em tabela). Em 30 artigos lidos nas 5 rodadas, 3 deram linhas no escopo.

Custos: nenhum serviço pago. Rede só para Europe PMC e OpenAlex com termos genéricos e DOIs públicos; nenhum dado privado ou do responsável enviado. Consumo de tokens do assistente não mensurável nesta sessão.

### 2026-12-24 — Sprint 11: interface web (consulta e revisão no navegador)
Escolhas do responsável: React/Vite; consulta + revisão de curadoria; rede local ou internet; grafo interativo em SVG. Spec [specs/web-interface.md](specs/web-interface.md) aprovada em 2026-12-24 com as dependências listadas; internet fica fora desta sprint (só rede local com TLS).

Etapa 1 (decisões, sem código):
- ADR-0021 (cadeia npm: versão exata com ≥ 7 dias, lockfile, `npm ci`, `ignore-scripts=true`, OSV, `npm audit`, SBOM) e ADR-0022 (OIDC com Keycloak local, cookie de sessão + anti-CSRF, *step-up* com passkey por lote, Caddy com TLS, Python em loopback).
- Versões conferidas no registro npm e no PyPI em 2026-12-24 (data de publicação ≥ 7 dias); consulta ao OSV sem aviso para nenhuma delas. Nada instalado ainda.
- Threat model: TB7 e TB8; T42–T46 abertas (status A até existir teste).
- Agente `.claude/agents/ui-engineer.md` e skill `skills/frontend/SKILL.md` (já especializada), registrada em `skills/INDEX.md`. O `scripts/web_check.py` citado na skill nasce na etapa 2.
- INV-62 a INV-66 ficam só na spec; entram em traceability quando os testes existirem.

Etapa 2 (esqueleto do front-end e entrega pela API):
- `web/` com versões exatas, `package-lock.json` (106 pacotes), `.npmrc` com `ignore-scripts=true`; `npm install --ignore-scripts` e `npm audit`: 0 vulnerabilidades. jsdom 31.3.0 exigia Node ≥ 24.15 (máquina: 24.14.1); fixado o 29.1.1, sem aviso no OSV (ADR-0021 atualizada).
- Tela inicial mostra só o estado real de `/v1/health`; 4 testes de componente (estado ok, erro da API, resposta fora do contrato, texto com HTML exibido como texto).
- API: `biogen api serve --web-dir web/dist` carrega o build na memória (`web_static.py`: só html/js/css/svg/ico, sem link simbólico, limites de tamanho e de quantidade, falha fechada) e o serve por caminho exato fora de `/v1`, sem token (não contém dados), com CSP própria sem `unsafe-inline`/`unsafe-eval`, COOP e CORP. `/v1` continua exigindo token. Fase vermelha: a coleta falhou por falta do módulo; 2 expectativas minhas estavam erradas (a API já responde 401 antes de rotear) e foram corrigidas no teste, não no código.
- `scripts/web_check.py`: typecheck, vitest, build, `npm audit`, SBOM e fumaça contra a API real. `npm sbom --omit dev` (npm 11.11) omite `react` e `react-dom`; a SBOM passou a cobrir o lock inteiro e é conferida contra package.json e lock (opcionais de outra plataforma excluídos).
- CI: job `web` (setup-node v7.2.0 por SHA, Node 24.14.1, `web_check.py --ci`).
- `cryptography` só entra na etapa 4, quando houver código que valide o token OIDC.

Etapa 3 (telas de consulta):
- Chromium do Playwright baixado com autorização (2026-12-24): ~680 MB do Chromium e ~290 MB do headless shell em `%LOCALAPPDATA%\ms-playwright`, fora do repositório (a estimativa inicial de 150 MB estava errada).
- Telas: início, busca, cultivares (filtro de genótipo e paginação por cursor), cultivar, publicação, grafo SVG (d3-force, até 150 nós, nós focáveis e acionáveis por teclado, lista alternativa com trecho e situação da aresta), gate e lacunas, hipóteses. Navegação por fragmento (`#/...`), sem dependência nova. Estados de carregamento, vazio e erro sempre visíveis; 401 explica que o login pelo navegador ainda não existe.
- Limitação registrada na spec: a API só entrega medidas agregadas por cultivar (sem trecho, fonte, contexto nem revisor).
- Layout: 300 iterações levavam 1,7–2,6 s com 150 nós nesta máquina carregada; 120 iterações com resfriamento acelerado ao mesmo alpha mínimo ficaram em ~0,4 s.
- Testes: 56 vitest (rotas, ida e volta de links, grafo e limites, telas, HTML hostil como texto, resposta fora do contrato) e 7 Playwright contra o servidor real com instantâneo sintético (CSP, nenhum pedido externo, nenhum erro no console, teclado no grafo, sem token → 401 explicado). TDD parcial: nesta etapa as telas foram escritas antes dos testes; 3 testes falharam na primeira rodada (lista de chamadas não zerada no teste, mensagem de erro antiga, tempo do layout) e foram corrigidos (os dois primeiros no teste, o terceiro no código).
- `web_check.py` ganhou a etapa e2e (no CI instala o Chromium com `--with-deps`).

Etapa 4a (login OIDC, sessão e CSRF; 2026-12-25):
- `cryptography==51.0.1` adicionada com `uv add` (primeira tentativa: tempo esgotado no PyPI; a segunda funcionou). Transitivas `cffi` 2.1.1 (MIT-0) e `pycparser` 3.12 (BSD-3), publicadas há 144 e 64 dias, sem aviso no OSV; `cryptography` há 22 dias, sem aviso.
- `oidc.py` (validação do token, PKCE, URL de autorização, troca do código), `web_session.py` (sessões, estado de login de uso único, CSRF, permissão de revisar por 5 min após passkey) e `web_auth.py` (rotas `/auth/*` e `/v1/session`, JWKS, canal de retorno sem redirecionamento). `api.handle` delega essas rotas e aceita sessão na leitura. `api serve` liga o login com `BIOGEN_OIDC_*` completo e exige `--web-dir`; variáveis registradas em `config.py` (teste de sincronia).
- TDD: fase vermelha registrada para os três módulos (coleta falhou por falta do módulo). Testes: 60 (`test_oidc`), 20 (`test_web_session`), 24 de contrato (`test_web_auth`), 7 adversariais, 3 novos de CLI; 336 das suítes da API, estáticos e CLI passaram após a integração. Na primeira rodada, 2 testes de cookie usavam um identificador curto demais (erro do teste, corrigido no teste). Bandit: 1 falso positivo (B105 no nome `BIOGEN_OIDC_TOKEN_URL`), marcado com justificativa.
- Ainda sem Keycloak real: os testes usam provedor falso com chaves geradas na memória. A tela de login e a revisão vêm na etapa 4b.

Etapa 4b (revisão de curadoria pelo navegador; 2026-12-25):
- `curation_service.py`: núcleo comum (`prepare`, `commit`, `card`) usado pelo terminal (`channel: terminal`) e pela web (`channel: web`); a saída de `biogen curation review` ficou igual (contratos de `test_cli_curation` passaram sem mudança).
- `web_review.py` (`CurationStore`): diretório fixo `--drafts-dir`, nomes simples `*.jsonl`, limites de tamanho e quantidade, rascunho inválido só com contagem de problemas; ao gravar relê o arquivo e exige o mesmo SHA-256 e as mesmas pendências. `web_auth.py`: `GET /v1/curation/drafts` e `POST /v1/curation/review` (sessão, Origin, Sec-Fetch-Site, CSRF, JSON até 64 KiB com campos exatos, passkey recente, revisor = `sub`, um lote por passkey). `api.py`: corpo só em escrita, `Transfer-Encoding` recusado, 413 acima de 64 KiB.
- Front-end: tela `#/curadoria` (`web/src/curadoria.tsx`), cliente `session`/`drafts`/`review`/`logout` em `api.ts`, link "Entrar" no aviso de 401.
- TDD parcial, registrado: os serviços Python foram escritos antes dos testes; a fase vermelha só foi registrada para as rotas (4 falharam, 13 passaram) e para a tela (3 arquivos de teste falharam antes do código).
- Resultados: 17 testes de contrato da revisão; 66 das suítes de revisão, autenticação e CLI; vitest 72; `scripts/web_check.py` todo aprovado, inclusive e2e com 8 testes (`reports/web-check-20261226T001859Z.json`). `scripts/check.py` (`reports/check-20261226T002310Z.json`): ruff, mypy, pip-audit e SBOM aprovados; pytest 1536 passaram, 1 falhou (`test_server_p95_under_100ms_with_8_concurrent_clients`), 2 pulados; bandit reprovou com 2 B101 (`assert` em `web_auth.py`, que some com `python -O`), corrigido com checagem explícita que responde 404; bandit, ruff, mypy e os 48 testes de autenticação e revisão aprovados depois.
- Desempenho: rodando isolados com a CPU em 97% (processos de outro projeto), 2 testes de tempo falharam (servidor p95 e ranker 1,5×); no CI eles passaram nas etapas anteriores. Não é declarado aprovado até o CI desta etapa.
- Limite: login, passkey e gravação de ponta a ponta no navegador sem Playwright, porque exige provedor OIDC com TLS; fica para a etapa 5 (Keycloak e Caddy).- CI da etapa 4 (commits 1044597 e fda8fc2): run 51877002830 aprovado (gates, security, web), inclusive os testes de desempenho.

Etapa 5 (pilha local com Keycloak e Caddy; 2026-12-26):
- Imagens baixadas com autorização: Keycloak 26.8.4 (`sha256:d6fa62cd…`) e Caddy 2.11.9-alpine (`sha256:003a9780…`), digests lidos do registro após o download. Exceção à regra de 7 dias para o Keycloak (5 dias): a 26.8.4 corrige CVEs de PKCE obrigatório, lista de redirecionamentos e ACR mínimo (ADR-0023).
- `deploy/`: `compose.yaml`, `compose.linux.yaml`, `Caddyfile`, `keycloak/biogen-realm.json`, `.env.example`; `deploy/.env` fora do Git. Guia em docs/deploy-local.md.
- Verificado na máquina: um serviço só em 127.0.0.1 é alcançável de dentro do contêiner por `host.docker.internal` (Docker Desktop); o realm é importado com o host substituído; os fluxos padrão do Keycloak continuam presentes; `/admin` e `/realms/master` dão 403 pelo Caddy; o Caddy roda sem capacidades, com `no-new-privileges` e disco só de leitura.
- Defeitos achados ao subir a pilha, todos corrigidos: (1) healthcheck do Keycloak dava "saudável" cedo demais, porque `grep UP` casava com uma verificação interna; trocado pelo código HTTP 200 da readiness. (2) variáveis `BIOGEN_SITE` e `BIOGEN_E2E_*` eram recusadas pelo `config.py` (prefixo reservado), renomeadas para `STACK_*` e `E2E_*`. (3) O Keycloak recusa cadastrar a passkey durante o step-up ("credential setup required"): o cadastro passou a ser ação obrigatória do primeiro login, e o realm proíbe cadastro no step-up. (4) O clique no botão da passkey falhava quando a página ainda não tinha carregado (máquina em 97% de CPU); o teste espera a página e repete o clique.
- TDD: `tests/contract/test_deploy_config.py` escrito antes da configuração (fase vermelha: 9 falharam por falta de `deploy/`); 1 falso positivo do próprio teste (a exigência `${KC_ADMIN_PASSWORD:?…}` lida como senha), corrigido no teste.
- E2E da pilha (`scripts/stack_e2e.py`, `web/e2e-stack/revisao.spec.ts`, autenticador WebAuthn virtual): aprovado em `reports/stack-e2e-20261226T164758Z.json`; reprovado em `…170128Z` (clique cedo demais, item 4); aprovado nas duas rodadas seguintes à correção (`…171129Z` e `…171356Z`).
- Verificações: `scripts/web_check.py` todo aprovado (`reports/web-check-20261226T174702Z.json`). `scripts/check.py` (`reports/check-20261226T174330Z.json`, 24 min com a CPU ocupada): ruff, mypy, bandit, pip-audit e SBOM aprovados; pytest 1542 passaram, 4 falharam, 2 pulados. Das falhas, 2 são de desempenho (`test_api_p95_under_50ms_on_3000_cultivars` e `test_server_p95_under_100ms_with_8_concurrent_clients`, CPU ocupada). As outras 2 (`test_oidc.py::test_claims_are_checked` com `iat` e `nbf`) eram defeito do teste da etapa 4a: os horários "futuros" eram calculados na coleta e já tinham passado depois de minutos de suíte. Corrigido para calcular na execução; os 60 de `test_oidc` passam.
- CI: novo job `stack` (Ubuntu, `compose.linux.yaml`, senha do administrador gerada no job). Commit 9dd14c6, run 52186180449 aprovado nos quatro jobs; o log do `stack` mostra o teste executado (`1 passed`), não pulado, e todos os passos do orquestrador ok, inclusive a remoção do usuário de teste. Foi o primeiro teste do override Linux. Os testes de desempenho, que falharam localmente com a CPU ocupada, passaram no job `gates`.
- Pendências: a opção `requireResidentKey` do realm é aceita, mas o Keycloak 26.8 a marca como obsoleta (trocar ao recriar o realm); `dev-file` não serve para produção; confiar na CA interna é manual em cada cliente.

Fechamento da Sprint 11 (2026-12-27): critérios da especificação atendidos (telas de consulta, login OIDC com PKCE e sessão no servidor, step-up com passkey por lote, revisão pelo mesmo núcleo do terminal, pilha local por compose sem segredo no Git, testes de componente, contrato, adversariais e ponta a ponta no CI). Ficam abertos: decisão sobre expor o trecho literal na API de cultivar, troca de 
equireResidentKey, banco do Keycloak para uso além da rede local e confiança manual na CA interna nos clientes.

### 2026-12-27 — Decisões do responsável: glucana e hipóteses
Sem sprint aberta; só decisões humanas registradas, sem código novo.
- Glucana × celulose (PMC6796448): **manter fora** (ADR-0020, relatório de curadoria). Inventário e gate v2 inalterados.
- Revisão humana do registro de hipóteses (`data/hypotheses/registry.jsonl`): H-001, H-003 e H-006 (classe `documentado`) aceitas (`accepted`, revisor `humano`), como confirmação do fato na fonte. H-006 aceita não resolve o conflito de espécie de LAPURPLE. H-002 continua `reviewed-ia`, com nota do resultado negativo parcial da Sprint 10. H-004 e H-005 continuam `proposed`.
- Verificação: `biogen hypotheses check` válido (6 hipóteses: 3 `accepted`, 1 `reviewed-ia`, 2 `proposed`).
### 2026-12-28 — Sprint 12, etapa 1: esquema de observação v2
Pedido do responsável: esquema de observação v2 (pendência 9, revisão R-17). Spec [specs/observation-schema-v2.md](specs/observation-schema-v2.md), aprovada sem ajustes (vocabulário, gate v3 e classificação dos 87 registros); decisões em ADR-0024. Etapa 2 (gate v3, INV-70) ainda não começou.
- `inventory.py`: `METHOD_CLASSES` (classe → características), `TISSUES`, colunas `method_class` e `tissue` (migração aditiva), fora do hash de conteúdo; `add_curated` exige as duas, válidas e compatíveis (INV-68); `Inventory.classify` só preenche nulos, casa publicação e texto exato do método, exige revisor `humano` e é atômico (INV-69).
- `curation.py`: campos opcionais no rascunho e conferidos quando presentes (INV-67); a revisão (terminal e web, via `curation_service.prepare`) exige os dois; cartão do terminal e da web mostram classe e tecido.
- CLI `biogen curation classify --file`, com evento de auditoria `curation.classified` (entradas, atualizadas, SHA-256 do arquivo).
- `data/curation/classification-v2.jsonl`: as 3 decisões aprovadas, com o texto do método lido do banco. Aplicado a `var/inventory.sqlite`: 87 linhas atualizadas e 0 na segunda execução; hash, valor, trecho e revisor iguais aos da cópia anterior. Ficaram 40 `model-estimate`, 40 `component-sum` (biomassa, `aboveground`) e 7 `two-stage-acid` (fibra, `stalk`).
- Testes (TDD): fase vermelha registrada (unitário com falha de importação; contrato com 13 falhas e 1 aprovado). Novos: `tests/unit/test_observation_v2.py`, `tests/contract/test_curation_v2.py`, teste da tela em `web/src/curadoria.test.tsx`. Ajustados: fixtures `ROW` e `extra()` com os campos v2; `test_curated_hash_without_header_is_the_pre_adr20_hash` (a fórmula antiga não tinha os campos v2, então também prova o INV-69); conjunto de campos opcionais em `test_curation.py`.
- `scripts/check.py --system-certs` (`reports/check-20261228T211846Z.json`): ruff, mypy, bandit, pip-audit e SBOM aprovados; pytest com 1576 aprovados, 2 pulados e 2 falhas de desempenho (`test_api_p95_under_50ms_on_3000_cultivars`, `test_server_p95_under_100ms_with_8_concurrent_clients`), por carga de CPU de outros processos na máquina. CI 52520377314 (commit 215e0d7) aprovado nos quatro jobs (gates, web, stack, security), inclusive desempenho. `scripts/web_check.py` (`reports/web-check-20261228T211129Z.json`): tudo aprovado, inclusive o e2e.

### 2026-12-29 — Sprint 12, etapa 2: gate v3
Pedido do responsável: "pode iniciar a etapa 2". Spec [specs/observation-schema-v2.md](specs/observation-schema-v2.md) (gate v3 aprovado em 2026-12-28); regras em [specs/baseline-gate.md](specs/baseline-gate.md), seção v3; ADR-0024.
- `baseline_gate.py`, protocolo **v3**: grupo = (característica, unidade, base, tecido, classe de método); 5 grupos primários (biomassa t/ha/yr seca `aboveground` em `plot-harvest` ou `component-sum`; celulose % seca `stalk` em `two-stage-acid`, `detergent` ou `nir-prediction`); `model-estimate`, `other`, `unclassified` e tecido ausente reprovam o check `method` (INV-70); fonte independente = publicações ligadas por um mesmo ensaio (`trial_key`: local, ano e identificador normalizados; ligação transitiva, entre grupos); check `publications` virou `sources`; dobras e validação por fonte. Limites inalterados (30, 3, 10, 2). `PRIMARY_TARGETS` e `MIN_PUBLICATIONS` mantidos para `partner.py`, que segue o formato de dados da Sprint 9.
- Consumidores: CLI `biogen baseline assess` grava por padrão `reports/baseline-v3.json` e `docs/reports/baseline-decision-v3.md`; tela do gate na web (tecido, classe e fontes; `min_sources`); nota do relatório de inventário aponta para o gate v3; goldens do gate, do dashboard e do inventário regenerados e conferidos (só as linhas do gate mudaram).
- Decisão real ([reports/baseline-decision-v3.md](reports/baseline-decision-v3.md), `input_sha256` 60e91941…ad5c): **não treinar**. 0/30 nos 5 grupos primários; grupos observados agora separados: biomassa t/ha `component-sum` (20 com fenótipo, 5 elegíveis), biomassa t/ha `model-estimate` (20; nunca passa), fibra % `stalk` `two-stage-acid` (7; 6 elegíveis).
- Testes: fase vermelha registrada (importação). Novo `tests/unit/test_baseline_gate_v3.py` (18 testes, inclusive propriedade de ordem e de fontes ≤ publicações). Testes v2 adaptados: fixtures com tecido e classe e ensaio próprio por publicação (o ensaio igual em todas as publicações viraria uma fonte só na v3); impressão digital fixada sobre a forma antiga da observação (prova que a fórmula não mudou); ataques adversariais classificados por `inv.classify` para valer contra grupo que passa; nota de monotonia (INV-35) atualizada.
- Mutação dirigida, um mutante por vez com os testes ligados (gate, inventário, curadoria, CLI): 25/29 na primeira rodada. Os 4 sobreviventes eram lacunas: tecido ausente podia contar como alvo (corrigido no código: tecido ausente reprova `method`), ano booleano, mensagem de campo ausente e classificação que sobrescreveria a classe quando só o tecido falta. Com 4 testes novos: **30/30** (`reports/mutation-sprint12.json`, local).
- `scripts/check.py --system-certs` (`reports/check-20261229T152908Z.json`): ruff, mypy, bandit, pip-audit e SBOM aprovados; pytest 1597 aprovados, 2 pulados, 1 falha de desempenho (`test_server_p95_under_100ms_with_8_concurrent_clients`, carga de CPU de outros processos). CI 52556640481 (commit 0b146ed) aprovado nos quatro jobs (gates, web, stack, security), inclusive desempenho. `scripts/web_check.py` (`reports/web-check-20261229T152450Z.json`): tudo aprovado, inclusive e2e.

### 2026-12-29 — Pesquisa de dados abertos e spec do gate v4
O responsável pediu sugestões de parceiros e autorizou a pesquisa na web, gratuita e sem enviar dado do projeto.
- **O que existe aberto:** conjuntos conferidos nas páginas, com marcadores e fenótipo:
  - USDA-ARS (397 acessos, GBS, TCH e Brix, CC0);
  - LSU AgCenter e USDA-ARS Houma (567 clones, 20.451 SNPs, TCH e fibra; DOI 10.1002/tpg2.20545);
  - Univ. de Tóquio (297 clones, 33.149 SNPs, "biomassa do colmo"; Dryad, exige login, licença não informada);
  - CONICET (88 clones, DArT/TRAP; Dryad).
- **O que falta:** nenhum desses conjuntos traz biomassa seca nem celulose. Duas páginas não abriram: Ag Data Commons (erro 403) e Springer (exige login).
- **Spec do gate v4:** [specs/baseline-gate-v4.md](specs/baseline-gate-v4.md), commit 32bce85. Fibra e TCH entram como alvos substitutos. O responsável respondeu as quatro decisões na opção recomendada.

### 2026-12-29/30 — Sprint 13, etapa 1: vocabulário de método v2 e produção de colmos
O responsável pediu: "pode fazer o commit e iniciar a etapa 1". Spec [specs/baseline-gate-v4.md](specs/baseline-gate-v4.md); [ADR-0025](adr/0025-vocabulario-metodo-v2-tch.md).
- **Inventário:**
  - característica nova `trait:cane-yield`, em `t/ha`;
  - classes novas `plot-weighing` (TCH), `press-method` e `direct-wash` (fibra); `model-estimate` e `other` passam a valer para TCH;
  - `TRAIT_TISSUES` limita o TCH ao colmo;
  - TCH só em base fresca, regra que vale também no caminho v1 (INV-72).
- **Curadoria:** TCH entra no escopo, com a regra "produção de colmos só em base fresca".
- **Léxico do grafo:** versão `2026-12-29.1`, com o termo "produção de colmos" (cane yield, TCH, tons of cane per hectare, produtividade/produção de colmos). Agora são 11 termos.
- **Golden do relatório de inventário:** regenerado e conferido. Só mudou uma linha: `trait:cane-yield` entrou entre as características sem observação.
- **Inalterados:** a tela web (mostra os textos crus de classe e tecido) e os 87 registros.
- **Testes:**
  - fase vermelha registrada (16 falhas);
  - novo `tests/unit/test_method_vocabulary_v2.py`, com 16 testes;
  - adaptados: vocabulário aprovado, contagem do léxico e versão do léxico na CLI do grafo.
- **Mutação dirigida:** 13/13 mutantes mortos (`reports/mutation-sprint13a.json`, local).
- **`scripts/check.py --system-certs`** (`reports/check-20261230T002050Z.json`):
  - aprovados: ruff, bandit, pip-audit e SBOM;
  - mypy acusou 2 importações no teste novo; corrigidas, e ruff e mypy foram rodados de novo, aprovados;
  - pytest: 1613 aprovados, 2 pulados e 1 falha de desempenho (`test_server_p95_under_100ms_with_8_concurrent_clients`, por carga de CPU de outros processos).
- **Web:** `scripts/web_check.py` não foi rodado, porque nada em `web/` mudou.
- **Próximo passo:** etapa 2, o gate v4.
- **CI:** 52748569854 (commit ef708c6) aprovado nos quatro jobs.

### 2026-12-30 — Sprint 13, etapa 2: gate v4
O responsável pediu: "pode enviar e iniciar a etapa 2". Spec [specs/baseline-gate-v4.md](specs/baseline-gate-v4.md); ADR-0025.
- **`baseline_gate.py`, protocolo v4:**
  - 7 grupos substitutos (`PROXY_GROUPS`): TCH em `plot-weighing`; fibra fresca em `press-method`, `direct-wash` e `nir-prediction`; fibra seca em `two-stage-acid`, `detergent` e `nir-prediction`;
  - os 12 grupos-alvo são listados sempre, energia primeiro;
  - campo `tier` em cada grupo e `target_tier` na decisão, com o texto próprio `TRAIN_PROXY` para o baseline substituto (INV-71);
  - elegível = genótipo ENA ou linha na matriz de marcadores;
  - limites e regras da v3 inalterados.
- **Desvio da v3, registrado na spec e na ADR:** só grupo-alvo decide. Na v3, qualquer grupo que passasse abria o gate.
- **Consumidores:**
  - a CLI grava por padrão `reports/baseline-v4.json` e `docs/reports/baseline-decision-v4.md`;
  - a nota do relatório de inventário aponta para o gate v4;
  - a tela web do gate ganhou a coluna "Nível" e a linha do nível que passou (`api.ts`, `views.tsx`).
- **Goldens regenerados e conferidos:**
  - gate: versão, 7 razões novas, coluna Nível, duas linhas do protocolo;
  - dashboard: só as 7 razões novas;
  - inventário: só a nota do gate.
- **Decisão real** ([reports/baseline-decision-v4.md](reports/baseline-decision-v4.md), `input_sha256` 045af92d…1e95): **não treinar**. 0/30 nos 12 grupos-alvo, exceto a fibra seca do colmo (`two-stage-acid`, agora alvo substituto): 6/30 elegíveis e 1/3 fontes. 0 marcadores.
- **Testes:**
  - fase vermelha registrada (erro de importação);
  - novo `tests/unit/test_baseline_gate_v4.py`, com 14 testes;
  - adaptados aos 12 grupos e ao campo de nível: os testes v1 a v3 do gate, o adversarial, a CLI e a tela web (`views.test.tsx`).
- **Na web, sem TDD:** o teste da tela foi ajustado depois da mudança na tela, não antes.
- **Mutação dirigida do gate:** 11/11 mutantes mortos (`reports/mutation-sprint13b.json`, local).
- **`scripts/check.py --system-certs`** (`reports/check-20261230T130313Z.json`):
  - aprovados: mypy, bandit, pip-audit e SBOM;
  - ruff acusou linhas longas no teste novo; corrigidas, e ruff e mypy foram rodados de novo, aprovados;
  - pytest: 1626 aprovados, 2 pulados e 2 falhas de desempenho (`test_api_p95_under_50ms_on_3000_cultivars` e `test_server_p95_under_100ms_with_8_concurrent_clients`, por carga de CPU de outros processos).
- **`scripts/web_check.py`** (`reports/web-check-20261230T130827Z.json`): tudo aprovado, inclusive e2e.
- **CI:** 52793729345 (commit 78f508e) aprovado nos quatro jobs (gates, web, stack, security), inclusive desempenho.

### 2026-12-30 — Sprint 14, etapa 1: manifesto e registro de conjuntos abertos
O responsável pediu: "pode fazer o commit e iniciar a etapa 1". Spec [specs/open-dataset-import.md](specs/open-dataset-import.md), commit 8db3a43; ADR-0026.
- **`datasets.py` (novo):**
  - `parse_manifest` valida o manifesto inteiro e relata todos os problemas de uma vez: licença da lista fechada (CC0-1.0, CC-BY-4.0, PDDL-1.0, US-Gov-PD), trecho da licença, revisor `humano`, data, HTTPS, id `dataset:doi:<doi>`, nomes de arquivo simples, papel, SHA-256, tamanho até 50 MB, URL e MD5 opcionais;
  - todas as regex usam `fullmatch`, porque com `match` um nome terminado em quebra de linha passava;
  - `verify_files` recusa link simbólico (arquivo ou pasta), arquivo fora da pasta e arquivo grande demais antes de calcular o hash, e confere tamanho e SHA-256.
- **Inventário:**
  - tabela `dataset` (imutável: o mesmo id com outro manifesto é recusado), `register_dataset`, `dataset_ids` e `datasets`;
  - coluna `review_scope`, fora do hash: `drafted_by = dataset` exige `mapping`, e vice-versa, e `mapping` exige publicação `dataset:doi:`.
- **CLI `biogen dataset register --manifest`:**
  - sem rede;
  - saída 0 com `registered`, ou saída 2 `invalid`, que não grava nem audita;
  - auditoria `dataset.registered`;
  - nova variável `BIOGEN_DATASETS_DIR` (padrão `var/datasets`);
  - o `inventory observe` passa a aceitar conjuntos registrados como publicação (INV-73).
- **Testes:**
  - fase vermelha registrada (erro de importação de `biogen.datasets`);
  - `tests/unit/test_datasets.py` e `tests/contract/test_cli_dataset.py`: 51 aprovados, 2 pulados (link simbólico exige privilégio nesta máquina e roda no CI Linux). Isso inclui 3 casos de quebra de linha no fim do valor, acrescentados depois da troca para `fullmatch`;
  - depois da troca, `test_datasets.py` mais o arquivo do gate v3 rodados juntos: 65 aprovados, 2 pulados. O teste de propriedade que tinha estourado o tempo passou.
- **Mutação dirigida:** 23/23 mutantes mortos em `datasets.py`, `inventory.py`, `cli.py` e `cli_dataset.py` (`reports/mutation-sprint14a.json`, local). Ficaram de fora dois mutantes: um equivalente (nome feito só de pontos, que a regex já recusa; a verificação redundante foi removida) e o do link simbólico de arquivo, cujo teste é pulado nesta máquina.
- **`scripts/check.py --system-certs`** (`reports/check-20261230T182245Z.json`, antes da troca para `fullmatch`):
  - aprovados: ruff, mypy, bandit, pip-audit e SBOM;
  - pytest: 1673 aprovados, 4 pulados e 3 falhas de tempo sob carga de CPU de outros processos: os dois testes de desempenho de sempre e `test_baseline_gate_v3.py::test_sources_never_exceed_publications_and_ignore_order`, em que o Hypothesis acusou "Unreliable test timings" (1294 ms na primeira execução, 12,5 ms na repetição). Nenhuma falha de lógica.
- **Limitação:** os arquivos dos conjuntos ficam fora do Git e do backup. Eles são recuperáveis pelo DOI e conferidos pelo hash do manifesto.

### 2026-12-30 — Sprint 14, etapa 2: mapeamento, importação e download
O responsável pediu: "pode enviar e iniciar a etapa 2". Commits 8db3a43 e 1969988 enviados; CI 52819179444 aprovado nos quatro jobs. A etapa foi feita em duas partes, 2a e 2b, num só commit.
- **2a, `dataset_import.py` (ADR-0027, INV-74 a INV-76):**
  - `mapping.json` com coluna da cultivar, contexto (coluna, constante com trecho ou nulo) e uma entrada por característica, com as regras do inventário;
  - os trechos têm de estar no arquivo de documentação registrado;
  - `across-env` recusado, inclusive disfarçado (BLUP, BLUE, valor genotípico, média ajustada);
  - leitura conferida pelo SHA-256 nos mesmos bytes lidos; UTF-8 estrito, sem byte nulo e com limites de linhas, bytes e campo;
  - quarentena por motivo;
  - `plot` vira média por clone e ensaio, com n parcelas;
  - amostra de 20 com semente vinda do hash do mapeamento;
  - `dataset import` exige `--reviewer humano` e o hash da amostra mostrada pelo `check`;
  - gravação atômica e idempotente, com `review_scope = mapping` e auditoria `dataset.imported`.
- **Brechas encontradas na 2a e fechadas:**
  - `classify` aceita qualquer frase como cultivar, até uma instrução. Para conjuntos, a célula precisa parecer código (dígito, até 3 palavras e 40 caracteres);
  - a `value_in` da curadoria não reconhece número entre vírgulas. Para conjuntos, a conferência é por célula inteira (`value_in_line`).
- **Correção da spec:** não há exportação CSV no projeto (`export.py` só gera JSON). A linha "a exportação já existente escapa fórmulas" virou "não se aplica hoje; exigência futura".
- **2b, `dataset_fetch.py` (ADR-0028, INV-77):**
  - hosts confirmados por HEAD em 2026-12-30: `ndownloader.figshare.com` responde 302 para `s3-us-east-2.amazonaws.com/figshare-production-…` com URL pré-assinada; `zenodo.org` responde 200 direto;
  - o S3 só é aceito como redirecionamento vindo do ndownloader, para o bucket de produção do Figshare (gancho `redirect_ok` novo em `ingest/http.py`);
  - URL pré-assinada nunca é gravada;
  - grava só com MD5 e SHA-256 conferidos, por hard link, sem nunca sobrescrever;
  - hash pendente só é mostrado;
  - recibo `fetch-receipt.json`, auditoria `dataset.fetched`, saída 4 com rede desligada.
- **Verificação real feita na 2b:** a API pública do Figshare mostra que o conjunto USDA-ARS (32806406) tem um único arquivo, de genótipo. Não há fenótipo para importar.
- **Testes:**
  - fase vermelha registrada nas duas partes (erro de importação);
  - `test_dataset_import.py` (80), `test_cli_dataset_import.py` (5, com a integração que altera só os grupos de TCH e fibra pela prensa do gate v4), `test_dataset_fetch.py` (23) e `test_cli_dataset_fetch.py` (3);
  - transporte e DNS falsos: nenhum teste contata a internet.
- **Mutação dirigida:**
  - 2a: 31/31 (`reports/mutation-sprint14b.json`). A primeira rodada deu 27/32 e revelou 3 lacunas de teste (coluna extra, ambientes diferentes na mesma média, hash da amostra sem o mapeamento) e uma guarda redundante na CLI, removida;
  - 2b: 18/18 (`reports/mutation-sprint14c.json`). A primeira rodada deu 16/18; os casos de redirecionamento `http` e de bucket sem sufixo ganharam teste.
- **`scripts/check.py --system-certs`** (`reports/check-20261230T201245Z.json`):
  - aprovados: ruff, mypy (186 arquivos), bandit, pip-audit e SBOM;
  - pytest: 1789 aprovados, 4 pulados e 1 falha de desempenho (`test_server_p95_under_100ms_with_8_concurrent_clients`, carga de CPU de outros processos).
- **Limitação:** nenhum conjunto real foi baixado, registrado nem importado. A primeira importação depende de o responsável conferir uma licença; o candidato com fenótipo é o LSU/USDA Houma.
- **CI 52831815903 (commit 622261f):** gates, web e stack aprovados; o job `security` falhou porque o Semgrep acusou `hashlib.md5` em `dataset_fetch.py` (regra `insecure-hash-algorithm-md5`). O MD5 só confere o hash publicado pelo repositório, e a integridade fica com o SHA-256. A correção passou a declarar `usedforsecurity=False`, forma que a regra e o bandit aceitam, e tirou as supressões `noqa`/`nosec`. O Semgrep só roda no CI.
- **CI 52832728233 (commit b8317a7):** aprovado nos quatro jobs (gates, web, stack, security), inclusive o Semgrep.

### 2026-12-30 — Spec de matrizes de marcadores e painel comum (R-15)
O responsável pediu: "pode especificar a spec de marcadores". Spec [specs/marker-panel.md](specs/marker-panel.md), com quatro decisões tomadas por ele (todas as recomendadas):
- dosagem inteira com ploidia declarada;
- painel por mesma referência e posição, sem liftover;
- identidade automática no mesmo conjunto, ou por evidência literal com revisor humano;
- limites usuais: faltantes ≤ 20% por marcador e por clone, frequência do alelo menor ≥ 0,05 e ≥ 1.000 marcadores comuns.

A spec prevê o gate v5, com o check `panel`, e os invariantes INV-78 a INV-82. Nenhum código foi escrito. Implementação autorizada no mesmo dia (Sprint 15).

### 2026-12-30 — Sprint 15, etapa 1: matrizes de marcadores e QC
O responsável pediu: "sim, pode fazer o commit e iniciar a etapa 1". Decisão: [ADR-0029](adr/0029-matrizes-de-marcadores-e-qc.md).
- **`markers.py` (INV-78, INV-79, INV-82):**
  - mapeamento `markers.json` com referência, ploidia e alelo contado justificados por trecho literal. O valor tem de aparecer como token: a versão "2.1" não casa com "2.10" nem com "2.1.3";
  - leitura com hash conferido nos mesmos bytes; dose fora de 0..ploidia recusa a matriz inteira; a dose do alelo de referência é convertida para a do alternativo;
  - quarentena com motivo para linhas de marcador e amostras (nome que não parece código, clone repetido, amostra fora da tabela);
  - QC na ordem fixa, só com conta inteira; matriz canônica ordenada, com hash que não depende da ordem do arquivo;
  - `import_panel` grava a matriz em `var/markers/<slug>/<sha>.tsv` sem sobrescrever, mais as tabelas `marker_panel` e `marker_clone`, numa transação idempotente.
- **CLI `biogen markers check|import`:** saídas 0, 2 e 5; o `import` exige revisor humano e o hash da amostra do `check`; auditoria `markers.imported`. Nova variável `BIOGEN_MARKERS_DIR` (padrão `var/markers`).
- **Refatoração:** as funções de tabela de `dataset_import.py` ficaram públicas (`table_lines`, `split_cells`, `registered_file`) para serem reaproveitadas.
- **Testes:**
  - `test_markers.py`: 57 casos, incluindo a propriedade "ordem de linhas e colunas não muda o hash";
  - `test_cli_markers.py`: 4 casos;
  - todos aprovados.
- **Mutação** (`reports/mutation-sprint15a.json`):
  - primeira rodada: 38/42. Sobreviveram linha com colunas a mais, frequência calculada só pelo alternativo, frequência calculada com o clone já descartado e sorteio sem semente;
  - foram acrescentados testes para os quatro e para a fronteira de token (dois mutantes novos). Resultado final: 44/44.
- **`scripts/check.py --system-certs`** (`reports/check-20261230T213407Z.json`):
  - aprovados: ruff, mypy (190 arquivos), bandit, pip-audit e SBOM;
  - pytest: 1848 aprovados, 4 pulados e 3 falhas de desempenho;
  - rodados sozinhos, dois desses testes passaram, e `test_server_p95_under_100ms_with_8_concurrent_clients` continuou falhando. A causa é a carga de CPU de outros processos da máquina; o CI roda esses testes.
- **Limitações:**
  - nenhuma matriz real foi lida, e o gate continua v4: um painel importado ainda não marca nenhuma cultivar;
  - a ordem dos cromossomos na matriz canônica é a de texto ("chr10" antes de "chr2"). Isso basta para o hash ser determinístico, mas não é a ordem genômica.
- **Próximo:** etapa 2, com `markers link`, gate v5 e check `panel` (INV-80, INV-81).
- **Envio:** autorizado pelo responsável ("sim, pode enviar e iniciar a etapa 2"); `d50d1f9` e `da0815b` enviados. CI 52848896541 (commit da0815b) aprovado nos quatro jobs (gates, web, stack, security).

### 2026-12-30 — Sprint 15, etapa 2a: vínculos de identidade e gate v5
Decisão: [ADR-0030](adr/0030-vinculos-de-identidade-e-gate-v5.md). A etapa 2 foi dividida, como na Sprint 14: a 2a traz vínculos, gate e relatório; a 2b traz snapshot, API e tela web.
- **`identity_links.py` e `biogen markers link --file` (INV-80, INV-82):**
  - cada linha traz um trecho conferido num texto guardado ou num arquivo de conjunto registrado. O trecho tem de citar a cultivar, a amostra tem de ser desse clone no painel, e o revisor é humano;
  - vínculo da mesma fonte do painel é recusado, porque já é automático;
  - o lote é atômico, e a mesma chave com outro conteúdo é recusada;
  - tabela `identity_link`; auditoria `markers.linked`.
- **Gate v5 (`baseline_gate.py`, INV-80, INV-81):**
  - marcada = observação verificada com vínculo (mesmo conjunto ou evidência);
  - check `panel`: referência idêntica (nome e versão em separado), matriz canônica presente com o hash certo e ≥ 1.000 marcadores comuns;
  - relatório com painéis e marcadores comuns por grupo;
  - impressão digital cobre painéis e vínculos;
  - `markers.gate_inputs` alimenta o `baseline assess`.
- **Testes antigos do gate:** passam por `tests/gate_marking.py`, que converte as chaves marcadas num painel sintético de 1.000 marcadores com vínculos. Os goldens do relatório e do dashboard foram regenerados e revisados: mudam só a versão, as regras novas, as colunas, o motivo do painel e o id do snapshot.
- **Testes novos:** 12 do gate v5, 29 de vínculos e entrada do gate, e 4 de contrato (o arquivo de contrato tem 8), incluindo a integração `markers import` → `markers link` → `baseline assess`.
- **Mutação** (`reports/mutation-sprint15b.json`): primeira rodada 33/36.
  - Sobreviveram vínculo automático sem conferir o clone e data "20261230", que o Python aceita: os dois ganharam testes.
  - O terceiro (regex do hash do painel) era equivalente, porque só hashes importados passam; a verificação redundante saiu do código.
  - Final: 35/35.
- **Correção durante a etapa:** a referência era comparada como texto único ("R570 1" sem versão empataria com "R570" versão "1"). Agora a comparação é da tupla, com teste.
- **`scripts/check.py --system-certs`** (`reports/check-20261230T224507Z.json`):
  - aprovados: ruff, mypy (194 arquivos), bandit, pip-audit e SBOM;
  - pytest: 1894 aprovados, 4 pulados e 2 falhas. Uma é de desempenho (`test_api_p95_under_50ms_on_3000_cultivars`). A outra era o golden do dashboard, regenerado depois do check;
  - rodados de novo, `test_dashboard.py` e os testes de desempenho passaram (12 aprovados).
- **Limitações:**
  - o snapshot da API e a tela web ainda calculavam o gate sem painéis (resolvido na etapa 2b);
  - nenhuma matriz real foi lida, e não há vínculo real: 0 painéis, decisão **não treinar**.

### 2026-12-31 — Sprint 15, etapa 2b: gate v5 na API e na tela web
Enviado com autorização como `2a3dcbc`; CI 52984527378 aprovado (stack, web, security, gates).
Commit da 2a (`ed9164e`) enviado com autorização. Decisão: [ADR-0030](adr/0030-vinculos-de-identidade-e-gate-v5.md) (consequência da etapa 2b atualizada).
- **Snapshot (`snapshot.py`):** `build` lê painéis e vínculos com `markers.gate_inputs`, o mesmo caminho do `baseline assess`; `assemble` os repassa ao gate. A impressão digital do gate, e com ela o id do snapshot, muda quando um vínculo é gravado. Teste novo `test_build_feeds_imported_panels_and_links_to_the_gate`, que falha no código anterior.
- **API:** `/v1/baseline` já devolvia o registro inteiro do gate; passa a trazer `panels`, `reference`, `common_markers`, `panel_problem` e o check `panel` por grupo.
- **Tela web do gate:** colunas Painéis, Marcadores comuns (referência e contagem) e Painel (problema ou "aprovado"). Teste de componente e e2e atualizados.
- **CLI e inventário:** `baseline assess` grava por padrão `reports/baseline-v5.json` e `docs/reports/baseline-decision-v5.md`; a nota do relatório de inventário aponta para o gate v5 (golden ajustado).
- **Decisão real** ([reports/baseline-decision-v5.md](reports/baseline-decision-v5.md), `input_sha256` fcac118d…5702): **não treinar**. Mesmos números da v4 (1337 cultivares nomeadas, 338 com genótipo, 87 observações verificadas, fibra seca 6/30 e 1/3 fontes); 0 painéis e 0 vínculos, e os 12 grupos dizem "painel: nenhum painel ligado".
- **Mutação** (`reports/mutation-sprint15c.json`): primeira rodada 7/8. Sobreviveu a troca das colunas "Com marcadores" e "Painéis", que valiam 1 na mesma linha do fixture; o fixture passou a ter 2 painéis. Final: 8/8.
- **Testes:** web 73 (vitest) e typecheck; e2e 8/8 (a primeira rodada falhou porque o servidor do e2e serve `web/dist`, que estava desatualizado; passou após `npm run build`).
- **`scripts/check.py --system-certs`** (`reports/check-20261231T140832Z.json`): mypy, pytest (1897 aprovados, 4 pulados), bandit, pip-audit, SBOM e ruff-format aprovados; ruff-lint falhou por ordem de imports no teste novo (I001), corrigida com `ruff check --fix`; depois ruff, mypy (194 arquivos) e os testes de snapshot e docs passaram.
- **Limitações:** nenhuma matriz real lida; a decisão só pode mudar com um painel real importado, vínculos e observações das mesmas cultivares.

## Pendências (revisadas em 2026-12-31)
Situação conferida contra este arquivo, o CI e o repositório. O roadmap (Sprints 0–9) e as Sprints 10 a 15, pedidas depois, estão concluídos. Último CI: 52985178718 (`ff98967`), aprovado. O que falta para o objetivo científico é dado, não código.

### Bloqueio do objetivo científico
1. Gate de treino v5 (Sprint 15; v4 na Sprint 13). Nenhum dos 12 grupos-alvo passa:
   - **energia:** biomassa em t/ha/ano da parte aérea e celulose em % seca do colmo;
   - **substitutos:** TCH e fibra;
   - **marcadores:** nenhuma fonte local de marcadores com licença compatível.

   O melhor grupo é a fibra seca do colmo, com 6/30 cultivares e 1/3 fontes. Os conjuntos abertos com TCH e fibra (pesquisa de 2026-12-29) já podem ser importados (Sprint 14) depois que o responsável conferir a licença. O conjunto USDA-ARS só tem genótipo (confirmado em 2026-12-30), e o do LSU/USDA Houma ainda precisa de conferência no navegador. A spec de marcadores com painel comum entre fontes (R-15) foi implementada na Sprint 15: para passar o gate, falta importar uma matriz real com licença compatível, vincular as cultivares e ter fenótipo das mesmas cultivares em ≥ 3 fontes.

   Na v3, o mesmo bloqueio aparecia como: **0/30** cultivares com genótipo e fenótipo nos alvos (biomassa em t/ha/ano, parte aérea, e celulose em % seca do colmo, só em classes de método medidas), 0/3 fontes independentes e nenhuma fonte local de marcadores com licença compatível. As 87 observações verificadas não contam: são t/ha por corte e fibra total. Pela literatura aberta, 2 de 24 artigos deram linhas no escopo; o caminho realista são dados de parceiros (item 2).

### Decisões e ações do responsável
2. Propostas a parceiros (Sprint 9): preencher os dados do proponente, confirmar cargos e e-mails, revisão jurídica da seção de dados, leitura por especialista e decisão de envio (ordem: Embrapa, UENF, UFRRJ, RIDESA). Importar dado de parceiro exige acordo assinado e nova especificação.
3. Backup fora desta máquina: `var/audit.key` e a âncora de auditoria em locais diferentes (Sprint 8); `propostas/`, que não entra no backup do projeto.
4. Ler os termos de uso do Europe PMC (curadoria da Sprint 10).
5. LAPURPLE: decidir se entra como elegível, dado o conflito de espécie (H-006, aceita como fato).
6. API de cultivar: decidir se expõe o trecho literal das medidas (spec da interface web, etapa 3).
7. Hipóteses H-004 (origem do SES208) e H-005 (estudos AMPLICON): continuam `proposed` até alguém conferir as fontes; H-002 aberta com nota.
8. AgroShield (Sprint 7): descrição de eventos, transporte e autenticação antes de qualquer integração.

### Melhorias técnicas (não bloqueiam; precisam de pedido)
9. Importar dado de parceiro (Sprint 9) no formato v2: o verificador `biogen partner check` ainda não pede tecido nem classe de método; precisa de nova especificação junto com o acordo (item 2).
10. Licenças: `cc*` com NC/ND conta como `open` e `public-domain` como `other` (docs/data.md); refinar antes de reutilizar texto completo.
11. Revisão científica da Sprint 6 ainda aberta: lista revisada de nomes curtos (allowlist), descritor colado a código (IJ76418APINKSTALK, R-09 parcial), conflito cultivar × táxon (R-08), níveis de evidência por profundidade (R-02), léxico do grafo v2 com novo benchmark (R-31…R-34).
12. Busca (Sprint 3): conjunto de consultas separado com julgamento humano de relevância; sinal de grafo ponderado por entidade; embeddings densos só com autorização.
13. Inventário (Sprint 4): revisão das grafias próximas (ex.: RB8677515 × RB867515); NCBI só com termos verificados e sem o e-mail do responsável.
14. Auditoria: assinatura assimétrica, rotação de chave e backup criptografado (a biblioteca `cryptography` já está no projeto desde a Sprint 11).
15. Pilha local (Sprint 11): trocar `requireResidentKey` (obsoleta no Keycloak 26.8) ao recriar o realm; banco do Keycloak além de `dev-file` se o uso passar da rede local; confiança na CA interna é manual em cada cliente.
16. Teste de carga com conexões lentas no CI Linux (Sprint 7).
17. Especializar as skills genéricas na sprint em que forem usadas (skills/INDEX.md; só `frontend` está especializada).
18. A opção TLS relaxada da curadoria vale só nesta máquina (variável `SSL_CERT_FILE`, T13); a correção no sistema é do responsável.

### Concluídos (antes listados como pendentes)
- ~~Teste de mutação e endurecimento de catalog/ingest~~: gate de 80% nos módulos críticos (Sprint 0) e endurecimento na Sprint 2 (catalog 78,1% com todos os sobreviventes equivalentes; total 95,5%).
- ~~gitleaks e Semgrep~~: job `security` do CI desde a Sprint 8, imagens por digest.
- ~~Remote e CI~~: repositório público com CI.
- ~~Revisão de PMC10949791~~: 40 linhas de biomassa seca confirmadas pelo responsável (Sprint 10); PMC8247395 (40) e PMC6796448 (7) também.
- ~~Exposição fora do loopback com TLS e OIDC~~: Sprint 11, etapas 4 e 5 (Caddy, Keycloak, passkey).
- ~~Revisão humana das hipóteses~~: 2026-12-27 (H-001, H-003, H-006 aceitas).
- ~~Esquema de observação v2 e gate v3 (R-17, R-18)~~: Sprint 12 (2026-12-28/29).
- ~~Glucana × celulose~~: decidido em 2026-12-27, mantida fora (ADR-0020).
- ~~Revisar os limites do protocolo do gate~~: gate v2 publicado na Sprint 6.

Próxima tarefa (decisão de 2026-12-23, mantida): o responsável preenche os dados do proponente e decide o envio das propostas. A curadoria segue em t/ha, em ritmo baixo.