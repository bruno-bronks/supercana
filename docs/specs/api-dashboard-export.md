# API local, dashboard e contrato de exportação (Sprint 7)

Roadmap: "dashboard, API e integração futura AgroShield". Requisitos: RF07 (dashboard: busca, grafo, evidências, lacunas e custos), RNF01 (menor privilégio, rede restrita), RNF03 (execução local, sem dependência paga). Desenho anterior: [api.md](../api.md). Decisão de stack: [ADR-0016](../adr/0016-api-stdlib-somente-leitura.md).

## Critério de aceite (proposto; o roadmap não traz um)
1. API `/v1` local, somente leitura, com autenticação obrigatória, erros RFC 9457 e paginação por cursor; o documento OpenAPI 3.1 e a implementação coincidem (teste de contrato).
2. Dashboard estático gerado a partir dos dados reais, cobrindo os cinco itens do RF07, sem script e sem recurso externo.
3. Contrato de exportação versionado para integração futura, gerado localmente e **sem transmissão**. O AgroShield não está descrito no repositório: nenhuma API, formato ou credencial dele é presumida.
4. Testes de segurança, adversariais, de propriedade, de integração (servidor real em loopback) e de desempenho aprovados; gates do projeto.

## Decisões
- Só biblioteca padrão (`http.server.ThreadingHTTPServer`), por decisão do responsável (2026-12-16). O núcleo da API é uma função pura `handle(snapshot, request) → response`, testável sem socket; o servidor é um adaptador fino.
- **Somente leitura.** Métodos aceitos: GET e HEAD. `POST /research-runs` e `POST /queries` de [api.md](../api.md) ficam fora: escrevem estado ou acionam LLM e exigem autorização, orçamento e idempotência (Sprint 8 ou posterior).
- **Instantâneo imutável.** Na partida o servidor lê inventário, catálogo, grafo, registro de hipóteses e auditoria, calcula priorização e gate, e serve só esse instantâneo. Dados novos exigem reiniciar. Cada resposta traz `snapshot_id`: SHA-256 das impressões digitais das entradas científicas (inventário, gate, catálogo, grafo e registro de hipóteses); a trilha de auditoria não entra, então eventos novos não mudam o identificador.
- **Zero Trust local.** Token portador obrigatório (`BIOGEN_API_TOKEN`, ≥ 32 caracteres, comparado em tempo constante); sem token o servidor não sobe. Endereço só de loopback (`127.0.0.1` ou `::1`); outro endereço é recusado: exposição remota exige TLS e OIDC atrás de proxy, fora do escopo. `/v1/health` é a única rota sem token e não devolve dado.
- **Dashboard estático.** `biogen dashboard build` gera um HTML único. Não precisa de servidor nem de token; CSP sem `unsafe-*` (estilo autorizado por hash); todo texto dinâmico escapado. A busca interativa fica na API (`/v1/search`) e na CLI; o dashboard mostra como usá-la.
- **Exportação neutra.** `biogen export bundle` grava em disco um envelope v1 (campos de [api.md](../api.md): `event_id`, `schema_version`, `run_id`, `occurred_at`, mais `event_type`, `producer`, `payload` e `payload_sha256`). Esquema em [contracts/export-v1.schema.json](../contracts/export-v1.schema.json). Só campos de uma lista permitida; nenhum código de rede no módulo.

## Rotas `/v1`
| Rota | Conteúdo | Origem |
|---|---|---|
| `GET /v1/health` | `{"status": "ok", "api_version": "1"}`, sem token | — |
| `GET /v1/cultivars?limit&cursor&genotype` | resumo por cultivar, paginado | relatório de inventário |
| `GET /v1/cultivars/{key}` | detalhe de uma cultivar | relatório de inventário |
| `GET /v1/evidence/{pub_id}` | publicação com proveniência e licença | catálogo |
| `GET /v1/graph?entity_id=…` (1 a 5) | publicações que mencionam todas as entidades, com evidência | grafo (`query_mentions`) |
| `GET /v1/search?q&k&mode` | busca híbrida local | catálogo (`HybridSearcher`) |
| `GET /v1/hypotheses` | registro validado | `data/hypotheses/registry.jsonl` |
| `GET /v1/priorities` | priorização sob incerteza | `prioritize` |
| `GET /v1/baseline` | decisão do gate | `baseline_gate` |
| `GET /v1/gaps` | lacunas do inventário | relatório de inventário |
| `GET /v1/metrics` | custos e auditoria: eventos por tipo, cadeia verificada, chamadas de LLM pagas registradas | auditoria + configuração |
| `GET /v1/openapi.json` | o próprio contrato | `src/biogen/openapi.json` |

Regras de requisição: alvo (caminho + consulta) ≤ 2048 bytes; parâmetro desconhecido ou repetido sem permissão → 400; `limit` inteiro 1–100 (padrão 50); `cursor` opaco (base64url da última chave), inválido → 400; corpo em GET → 400; método fora de GET/HEAD → 405 com `Allow`. Token só no cabeçalho `Authorization: Bearer`; token na URL não é aceito.

Respostas: `application/json; charset=utf-8` ou `application/problem+json` (RFC 9457: `type`, `title`, `status`, `detail`). Cabeçalhos em toda resposta: `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, `Referrer-Policy: no-referrer`. Erro interno → 500 genérico, sem rastro de pilha. O cabeçalho `Server` não traz versão.

## Invariantes
- INV-42 somente leitura: só GET e HEAD; nenhuma rota altera o instantâneo nem arquivo; HEAD devolve os cabeçalhos de GET sem corpo.
- INV-43 autenticação: toda rota `/v1` exceto `health` exige o token exato; sem token configurado (ou < 32 caracteres) ou com endereço fora de loopback o servidor não sobe.
- INV-44 contrato: rotas implementadas = caminhos do OpenAPI; cada resposta 2xx conforma ao esquema declarado; todo erro é problem+json com `status` igual ao código HTTP.
- INV-45 paginação: seguir os cursores a partir da primeira página devolve a coleção inteira, ordenada, sem repetição, para qualquer `limit` válido.
- INV-46 dashboard: nenhum `<script>`, nenhum recurso externo, CSP sem `unsafe-*`; todo texto vindo de dados é escapado.
- INV-47 exportação: `payload_sha256` = SHA-256 do JSON canônico do payload; só campos permitidos; determinística para o mesmo instantâneo e relógio; sem transmissão.

## Ameaças novas
T32 acesso local indevido ou vazamento do token; T33 XSS no dashboard por título ou enunciado; T34 exfiltração pela exportação ou integração futura. Ver [threat-model.md](../threat-model.md).

## Fora do escopo
Escrita, execução de pesquisa, LLM pela API, exposição remota, CORS, integração real com o AgroShield (aguarda descrição do sistema pelo responsável), OpenTelemetry.
