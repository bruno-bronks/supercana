# ADR-0016 — API local somente leitura na biblioteca padrão, dashboard estático e exportação neutra
Status: aceito · Data: 2026-12-16

Contexto: a arquitetura previa "API FastAPI /v1" para a Sprint 7. O runtime não tem dependências (ADR-0007), e cada dependência nova exige autorização e ADR. O roadmap pede também dashboard (RF07) e "integração futura AgroShield", sistema que não está descrito no repositório. O responsável escolheu, em 2026-12-16, só biblioteca padrão e contrato neutro para a integração.

Decisão:
- **API** em `http.server.ThreadingHTTPServer`, somente GET/HEAD, só em loopback, com token portador obrigatório (`BIOGEN_API_TOKEN`). O núcleo é uma função pura sobre um instantâneo imutável construído na partida; o servidor só traduz HTTP. Contrato em OpenAPI 3.1 escrito à mão (`src/biogen/openapi.json`, servido em `/v1/openapi.json`) e conferido por teste contra a implementação.
- **Dashboard** como HTML estático gerado pela CLI, sem JavaScript, com CSP restritiva e escape de todo texto vindo de dados.
- **Integração futura** só como envelope de exportação versionado (`docs/contracts/export-v1.schema.json`) gravado em disco; nenhum transporte, endpoint ou credencial de terceiro.

Alternativas rejeitadas:
- FastAPI + ASGI agora: quatro ou mais dependências de runtime para uma API local de leitura; pode substituir o adaptador depois sem mudar o contrato.
- Dashboard servido pela API com JavaScript: exigiria token no navegador, CORS e CSP com script; o HTML estático entrega o RF07 com superfície menor.
- Cliente para o AgroShield: sem descrição do sistema seria API inventada.

Consequências: nenhuma dependência nova; superfície de ataque restrita a loopback e leitura. Sem atualização ao vivo: dados novos exigem reiniciar o servidor ou gerar de novo o dashboard. Exposição remota, escrita e LLM pela API ficam para quando houver TLS, OIDC, orçamento e idempotência (Sprint 8 ou posterior).
