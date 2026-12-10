# Requisitos e aceitação
| ID | Requisito | Aceitação |
|---|---|---|
| RF01 | Ingestão de metadados científicos | DOI/PMID/accession, origem, data, licença e hash registrados; deduplicação |
| RF02 | Catálogo de cultivares | Identidade, sinônimos, espécie, fonte e condições de medição |
| RF03 | Grafo científico | Arestas tipadas com evidência e versão; exportação JSON/GraphML |
| RF04 | Pesquisa híbrida | Resposta com fontes recuperáveis ou abstinência |
| RF05 | Orquestração | Estado persistido, limites, retry e idempotência |
| RF06 | Custos | Tokens, latência, chamadas e orçamento por execução |
| RF07 | Dashboard | Busca, grafo, evidências, lacunas e custos |
| RF08 | Predição opcional | Baseline e avaliação independente somente com dados suficientes |
| RF09 | Roteamento de modelos | Modelo e esforço por complexidade e risco; teto configurável; tarefa crítica nunca rebaixada em silêncio; chamada só com orçamento reservado ([spec](specs/model-routing.md)) |
| RNF01 | Segurança | Menor privilégio, rede restrita, sem segredos em logs |
| RNF02 | Reprodutibilidade | Dados, código, parâmetros e sementes versionados |
| RNF03 | Portabilidade | Execução local, Docker opcional, sem dependência paga obrigatória |
| RNF04 | Qualidade | Gates de testes e segurança em CI |
| RNF05 | Observabilidade | Logs JSON com run_id, agent_id e policy_version; métricas de runs, tokens e custo; sem segredos |
| RNF06 | Auditoria | Trilha somente-anexação com cadeia de hash verificável; adulteração detectada |
| RNF07 | Orçamento de tokens | Limites por dimensão aplicados antes da execução; estimativas marcadas; parada ao atingir limite |

Rastreabilidade: [specs/traceability.md](specs/traceability.md).
Fora do MVP: laboratório físico, criação de cultivar, Kubernetes, treinamento de foundation model, publicação automática e comercialização.
