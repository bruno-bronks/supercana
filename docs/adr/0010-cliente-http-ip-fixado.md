# ADR-0010 — Cliente HTTP com IP fixado (stdlib)
Status: aceito · Data: 2026-12-10
Contexto: na Sprint 0, `policy.validate_url` validava a resolução DNS, mas a conexão resolvia o nome de novo, o que deixava uma janela TOCTOU para DNS rebinding (threat model T02). O runtime deve continuar sem dependências (ADR-0007).
Decisão: `biogen.ingest.http.SafeHttpClient` sobre `http.client`/`ssl` da stdlib.
- `policy.resolve_validated` devolve host e IPs já validados (todos globais). `PinnedTransport` conecta ao IP validado; SNI e verificação de certificado usam o nome do host (INV-15).
- Cada redirect passa pela mesma validação, com no máximo 3 saltos.
- Limites: timeout 15 s; corpo até 5 MB (lido em blocos, abortado ao exceder); `Accept-Encoding: identity`, que evita bombas de compressão.
- Retentativas só para 429/5xx: no máximo 2; `Retry-After` limitado a 60 s; backoff de 1, 2… s.
- Sem cookies, sem credenciais e sem proxy implícito.
Alternativas: httpx/requests com adaptador de resolução (dependência de runtime; rejeitada); manter a validação sem fixar o IP (TOCTOU).
Consequências: o transporte é uma interface (`Transport`), logo os testes adversariais rodam sem rede. A cadeia de confiança TLS é a do `ssl.create_default_context()`, sujeita à configuração da máquina (T13).
