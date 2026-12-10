# Segurança e threat model
Referenciais: OWASP ASVS/API Security/LLM Top 10, STRIDE, MITRE ATLAS, NIST SSDF/AI RMF, SLSA. Ativos: credenciais, código, dados, evidências, orçamento e integridade dos resultados.
| Ameaça | Controle | Teste |
|---|---|---|
| Prompt injection em artigos | Conteúdo não confiável, ferramentas autorizadas por política externa ao LLM | Artigo malicioso não dispara ferramenta |
| SSRF | Allowlist HTTPS, bloquear IPs privados/metadata, validar redirecionamentos e DNS | URLs privadas e redirects negados |
| Exfiltração | Rede restrita, redaction, escopo por agente | Segredo sintético não sai |
| Poisoning | Hash, proveniência, quarentena, revisão | Fonte adulterada rejeitada |
| Execução arbitrária | Sem shell para agentes científicos; sandbox, usuário não root | Comando não autorizado negado |
| Dependência maliciosa | Lockfile, revisão, SBOM, scan, versões fixadas | CI bloqueia dependência crítica |
| Abuso de orçamento | Limites de passos/tokens/chamadas e timeout | Workflow interrompido |
| Acesso indevido | RBAC, isolamento, autenticação quando exposto | Testes negativos de autorização |
| Perda de dados | Backup e restauração testada | Restore com hashes iguais |
MCP: somente servidores revisados, ferramentas allowlisted, leitura por padrão, aprovação humana para efeitos externos. Não expor Docker socket. Segredos fora de Git; logs sem conteúdo sensível. TLS e OIDC quando houver serviço remoto. Não testar sistemas externos sem autorização.
Incidente: interromper execução, isolar, preservar logs, revogar credenciais, corrigir, testar, restaurar e documentar. Vulnerabilidades altas/críticas bloqueiam release salvo processo formal de exceção documentado e aprovado; críticas exploráveis não liberadas.
