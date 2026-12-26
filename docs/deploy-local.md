# Pilha local: interface web com login e TLS

Sprint 11, etapa 5 ([ADR-0023](adr/0023-pilha-local-keycloak-caddy.md)). Só gratuito e local: Docker, Keycloak e Caddy. Nenhum dado sai da máquina.

## Componentes
| Serviço | Onde escuta | Papel |
|---|---|---|
| Caddy (`deploy/Caddyfile`) | `STACK_BIND`:8443 (interface) e :8444 (login) | TLS com CA interna; único ouvinte na rede |
| Keycloak (`deploy/keycloak/biogen-realm.json`) | 127.0.0.1:8080 | Login OIDC, passkey; administração só aqui |
| `biogen api serve` | 127.0.0.1:8765 | API, interface e revisão (INV-65) |

## Subir
1. `copy deploy\.env.example deploy\.env` e preencha `KC_ADMIN_USER` e `KC_ADMIN_PASSWORD` (senha forte; o arquivo fica fora do Git). Para a rede local, `STACK_SITE` = nome desta máquina na rede e `STACK_BIND` = IP dela.
2. `docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --wait` (no Linux, acrescente `-f deploy/compose.linux.yaml`).
3. Configure o servidor (no `.env` da raiz ou no ambiente), trocando `localhost` por `STACK_SITE`:
   ```
   BIOGEN_OIDC_ISSUER=https://localhost:8444/realms/biogen
   BIOGEN_OIDC_CLIENT_ID=biogen-web
   BIOGEN_OIDC_AUTHORIZE_URL=https://localhost:8444/realms/biogen/protocol/openid-connect/auth
   BIOGEN_OIDC_TOKEN_URL=http://127.0.0.1:8080/realms/biogen/protocol/openid-connect/token
   BIOGEN_OIDC_JWKS_URL=http://127.0.0.1:8080/realms/biogen/protocol/openid-connect/certs
   BIOGEN_OIDC_REDIRECT_URI=https://localhost:8443/auth/callback
   BIOGEN_OIDC_WEBAUTHN_ACR=passkey
   ```
4. `uv run biogen api serve --port 8765 --web-dir web/dist` (com `npm run build` feito em `web/`).
5. Abra `https://localhost:8443/`.

## Usuários
No console (http://127.0.0.1:8080/admin, realm `biogen`): crie o usuário com nome, e-mail, senha e a ação obrigatória **Webauthn Register Passwordless**. No primeiro login a pessoa cadastra a passkey (Windows Hello, chave FIDO2 ou celular); depois, cada lote de revisão pede senha e passkey.

## Confiar no certificado
A raiz da CA interna fica no volume do Caddy:
`docker compose -f deploy/compose.yaml cp caddy:/data/caddy/pki/authorities/local/root.crt caddy-root.crt`.
Importe em cada cliente da rede (no Windows: certificados do usuário, "Autoridades de Certificação Raiz Confiáveis"). Sem isso o navegador avisa e a passkey não funciona.

## Testar o fluxo completo
`uv run python scripts/stack_e2e.py [--up] [--down] [--linux]`: cria um usuário de teste com senha aleatória, roda `web/e2e-stack` no Chromium com autenticador WebAuthn virtual contra dados sintéticos e apaga o usuário. Relatório em `reports/stack-e2e-<UTC>.json`. O teste sobe o próprio servidor em 127.0.0.1:8765: pare o servidor real antes.

## Parar
`docker compose -f deploy/compose.yaml down` mantém os dados (usuários, passkeys). `down -v` apaga os volumes e todos os usuários do Keycloak: só com intenção.

## Limites
- Banco `dev-file` do Keycloak: poucos usuários, sem alta disponibilidade.
- Exposição na internet fora do escopo (INV-65).