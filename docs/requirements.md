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
| RNF01 | Segurança | Menor privilégio, rede restrita, sem segredos em logs |
| RNF02 | Reprodutibilidade | Dados, código, parâmetros e sementes versionados |
| RNF03 | Portabilidade | Execução local, Docker opcional, sem dependência paga obrigatória |
| RNF04 | Qualidade | Gates de testes e segurança em CI |
Fora do MVP: laboratório físico, criação de cultivar, Kubernetes, treinamento de foundation model, publicação automática e comercialização.
