# ADR-0023: pilha local com Keycloak e Caddy em Docker Compose

Data: 2026-12-26. Status: aceito pelo responsável (autorização da etapa 5 em 2026-12-26). Especificação: [web-interface.md](../specs/web-interface.md). Uso: [deploy-local.md](../deploy-local.md).

## Contexto
A ADR-0022 decidiu login OIDC com Keycloak local, passkey no step-up e TLS por Caddy, com o servidor Python só em loopback (INV-65). Faltava montar a pilha de forma reproduzível, sem segredo no Git, e testar o fluxo completo num navegador real.

## Decisão
1. **Compose versionado** em `deploy/`: Keycloak 26.8.4 e Caddy 2.11.9 fixados por digest; contêineres sem capacidades (`cap_drop: [ALL]`) e com `no-new-privileges`; Caddy com sistema de arquivos só de leitura. Senha do administrador do Keycloak só em `deploy/.env` (fora do Git), obrigatória.
2. **Python fora do Docker**, em 127.0.0.1:8765. No Docker Desktop, o Caddy o alcança por `host.docker.internal` (testado: um serviço só em 127.0.0.1 responde de dentro do contêiner). No Linux, onde isso não funciona, `compose.linux.yaml` põe só o Caddy na rede do host.
3. **Keycloak no mesmo site da interface**: mesmo host, porta 8444 (a interface fica na 8443). O cookie `SameSite=Strict` só volta na chegada do step-up se o Keycloak for do mesmo site; outro domínio quebraria o step-up.
4. **Administração fora da rede**: o Caddy responde 403 a `/admin` e `/realms/master`; o console e o canal de retorno (troca do código, JWKS) ficam em http://127.0.0.1:8080.
5. **Passkey cadastrada no primeiro login** como ação obrigatória definida pelo administrador; o step-up só autentica com ela. O Keycloak recusa cadastrar credencial no meio do step-up, e o realm deixa isso explícito (`userSetupAllowed: false`).
6. **Níveis de autenticação**: `acr` `pwd` = nível 1 (senha) e `passkey` = nível 2 (WebAuthn sem senha, verificação do usuário obrigatória) com idade máxima 0, ou seja, passkey de novo a cada step-up. Como o servidor pede `prompt=login`, o step-up também pede a senha de novo.
7. **Exceção à regra de 7 dias**: a 26.8.4 saiu 5 dias antes da adoção, mas corrige CVEs que atingem este desenho (PKCE obrigatório do cliente ignorado num ponto de entrada; contorno da lista de redirecionamentos; ACR mínimo ignorado na redefinição de credencial). A 26.8.3 não tem essas correções.

## Alternativas rejeitadas
- **Python dentro do Docker**: o servidor recusa escutar fora de loopback (INV-65); no contêiner ele teria de escutar em todas as interfaces da rede interna.
- **Keycloak em outro domínio**: quebra o `SameSite=Strict` no step-up.
- **Cadastrar a passkey durante o step-up**: o Keycloak recusa, e isso misturaria cadastro de credencial com confirmação de lote.
- **Banco PostgreSQL para o Keycloak**: mais um serviço para um uso de poucas pessoas; o `dev-file` basta na rede local. Para cloud, trocar por banco gerenciado (fora do escopo).

## Consequências
- Testes: `tests/contract/test_deploy_config.py` (configuração) e `web/e2e-stack/revisao.spec.ts` via `scripts/stack_e2e.py` (fluxo completo com autenticador WebAuthn virtual), local e no job `stack` do CI.
- Os clientes da rede local precisam confiar na raiz da CA interna do Caddy (ver deploy-local.md); o teste usa `ignoreHTTPSErrors`.
- `dev-file` não é para produção nem para muitos usuários; a migração para banco real fica para a fase de cloud.