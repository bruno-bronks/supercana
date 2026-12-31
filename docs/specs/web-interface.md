# Especificação — Interface web (Sprint 11, proposta)

Status: **aprovada pelo responsável em 2026-12-24**, com autorização das dependências e imagens abaixo (ADR-0021, ADR-0022). Versões fixadas na ADR-0021.

Pedido do responsável (2026-12-24): abrir uma sprint de interface. Escolhas (2026-12-24):
- **Tecnologia:** framework (React com Vite).
- **Escopo:** consulta e revisão de curadoria no navegador.
- **Acesso:** rede local ou internet.
- **Grafo:** desenho interativo em SVG.

Requisitos ligados: RF07 (dashboard), RF02 e RF08 (curadoria), RNF01, RNF02, RNF05. Base: API `/v1` somente leitura da Sprint 7 ([api-dashboard-export.md](api-dashboard-export.md)) e curadoria da Sprint 10 ([published-phenotype-curation.md](published-phenotype-curation.md)).

## Problema central
A revisão de curadoria só grava medida confirmada por uma pessoa (INV-56). Hoje isso é garantido por terminal interativo (T39, controle de processo). No navegador, um clique pode vir de um script ou de um agente com acesso ao navegador. A interface só pode aceitar revisão web se trouxer prova mais forte de presença humana do que o terminal.

## Arquitetura proposta
1. **Front-end** em `web/` (React + TypeScript + Vite). O build gera arquivos estáticos; o servidor Python os entrega na mesma origem da API (sem CORS). Nada de CDN: tudo vem do build local.
2. **API** atual estendida, ainda com biblioteca padrão para HTTP: rotas de leitura (as de hoje) e rotas de revisão (`/v1/curation/drafts`, `/v1/curation/review`), com sessão por cookie `HttpOnly`, `Secure`, `SameSite=Strict` e token anti-CSRF.
3. **Login (OIDC)** com provedor de identidade **local**: Keycloak em Docker, nesta máquina. Nenhum dado de identidade vai para serviço externo.
4. **Prova de presença humana para revisar:** passkey (WebAuthn) com verificação do usuário (PIN ou biometria do Windows Hello), exigida pelo Keycloak como *step-up* imediatamente antes de cada lote de revisão. O servidor só aceita a revisão com `acr` de WebAuthn e `auth_time` recente (≤ 5 min).
5. **TLS** na rede local: Caddy em Docker, com autoridade certificadora interna, na frente do servidor Python, que continua escutando só em 127.0.0.1.
6. **Internet:** fora desta sprint. Exige domínio, certificado público e exposição de porta; provavelmente envolve serviço pago ou decisão de rede. Fica registrado como etapa posterior.
7. **Grafo:** SVG com layout de forças calculado no navegador (`d3-force`), limitado a N nós (padrão 150) para manter o desempenho.

## Login e sessão (etapa 4a, implementado em 2026-12-25)
- Configuração por `BIOGEN_OIDC_*` (emissor, cliente, URL de autorização vista pelo navegador, URLs de troca e JWKS no canal de retorno, `redirect_uri` em https, `acr` de passkey). Sem nenhuma, o login fica desligado; configuração parcial impede o servidor de subir. O canal de retorno só aceita https ou http para loopback literal e nunca segue redirecionamento.
- Rotas: `GET /auth/login`, `GET /auth/callback`, `GET /auth/stepup` (pede `acr_values`, `max_age=0`, `prompt=login`), `POST /auth/logout` (CSRF e `Origin`), `GET /v1/session` (`sub`, token anti-CSRF, `review_allowed`, `review_until`). Leitura de `/v1` aceita sessão ou token portador.
- Token: só RS256/ES256 pelo `kid` do JWKS (recarga por `kid` desconhecido no máximo a cada 5 min); `jku`, `jwk`, `x5u`, `x5c` e `crit` recusados; `iss`, `aud`/`azp`, `exp`, `iat`, `nbf` (60 s de tolerância), `nonce` e `sub` conferidos; `iss` do retorno conferido (RFC 9207).
- Sessão em memória: identificador e token anti-CSRF de 256 bits, 30 min ociosa, 8 h no máximo, 100 sessões; novo identificador a cada login; o step-up troca o token anti-CSRF. Eventos `auth.login`, `auth.stepup`, `auth.logout`, `auth.failed` na trilha de auditoria, sem o token.

## Revisão de curadoria (etapa 4b, implementado em 2026-12-25)
- `api serve --drafts-dir` (padrão `var/curation/drafts`): diretório fixo de rascunhos. Só nomes simples `*.jsonl` (até 100 caracteres), até 50 arquivos de até 5 MB; link simbólico e arquivo fora do diretório recusados.
- `GET /v1/curation/drafts` (sessão): lista cada rascunho como `valid` (SHA-256, linhas, já gravadas, cartões das pendências), `invalid` (só a contagem de problemas, sem linhas) ou `unreadable`.
- `POST /v1/curation/review` (sessão, `Origin`, `Sec-Fetch-Site`, CSRF, `Content-Type: application/json`, corpo até 64 KiB com exatamente `draft`, `draft_sha256`, `decisions`): exige passkey recente (403 sem ela); o arquivo é lido de novo e precisa ter o mesmo SHA-256 (409) e as mesmas pendências (409); cada pendência exige `confirmed`, `rejected` ou `skipped` (400). Revisor = `sub` do token; nada no corpo escolhe o revisor. Grava com o mesmo núcleo do terminal (`curation_service.prepare`/`commit`) e audita `curation.reviewed` com `channel: web`. Um lote por passkey: o step-up é consumido depois de gravar; recusas não o consomem.
- Corpo de requisição: só nas rotas de escrita; `Transfer-Encoding` sempre recusado; acima de 64 KiB, 413.
- Tela `#/curadoria`: sem sessão, link "Entrar"; nenhuma decisão vem marcada; o botão só habilita com todas decididas. Sem passkey recente, o botão guarda as decisões no `sessionStorage` e vai a `/auth/stepup`; na volta elas só são restauradas se o SHA-256 e a contagem baterem.
- O terminal (`biogen curation review`) passou a usar o mesmo núcleo, com `channel: terminal` na auditoria.
- Limite desta etapa: o fluxo completo no navegador (login, passkey, gravação) não tem teste Playwright porque exige um provedor OIDC com TLS; ele entra na etapa 5 com Keycloak e Caddy. Até lá, o fluxo é coberto pelo contrato HTTP com provedor falso e pelos testes de componente.

## Pilha local (etapa 5, implementado em 2026-12-26)
- `deploy/compose.yaml`: Keycloak 26.8.4 e Caddy 2.11.9 por digest, sem capacidades, `no-new-privileges`; senha do administrador só em `deploy/.env`. `deploy/compose.linux.yaml` para Linux (Caddy na rede do host). Guia: [deploy-local.md](../deploy-local.md); decisões: [ADR-0023](../adr/0023-pilha-local-keycloak-caddy.md).
- Caddy com CA interna: interface em 8443 e Keycloak em 8444, no mesmo host (o cookie `SameSite=Strict` precisa voltar no step-up); `/admin` e `/realms/master` respondem 403 pela rede.
- Realm `biogen`: cliente público `biogen-web` com PKCE S256, redirecionamento exato, sem fluxo implícito nem senha direta; `acr` `pwd` (nível 1) e `passkey` (nível 2, idade máxima 0); passkey com verificação do usuário obrigatória, cadastrada no primeiro login por ação obrigatória; nada de cadastro de credencial durante o step-up.
- E2E completo (`scripts/stack_e2e.py`, `web/e2e-stack`): login com senha, cadastro da passkey, revisão bloqueada sem step-up, step-up com senha e passkey (autenticador WebAuthn virtual do Chromium), decisões restauradas, lote gravado, um lote por passkey. Local e no job `stack` do CI.

## Telas
- **Busca:** texto livre, filtros (genótipo, característica, programa), paginação.
- **Cultivar:** metadados ENA e medidas verificadas. Etapa 3 (2026-12-24): a API `/v1/cultivars/{key}` entrega as medidas agregadas por característica, unidade e base (n), sem trecho, fonte, contexto ou revisor; a tela mostra só isso e diz que o restante está no inventário local. Expor o trecho exige mudar o contrato da API (decisão pendente).
- **Grafo:** desenho interativo; clique abre a entidade e as evidências.
- **Lacunas e gate:** decisão do gate vigente (v5 desde a Sprint 15) com as razões, grupos e contagens; por grupo, nível, painéis ligados, referência com marcadores comuns e o problema do painel (ou "aprovado").
- **Hipóteses:** H-001 a H-006 com nível de evidência (só leitura).
- **Curadoria:** lista de rascunhos que passam no `check`; cartão igual ao do terminal; confirmar, rejeitar ou pular por linha; envio do lote só depois do *step-up* com passkey.

## Dependências que precisam de autorização
Versões exatas e hashes serão fixados em `package-lock.json` e `uv.lock` depois de conferir repositório, licença e avisos de segurança, como foi feito com o Graphify.

| Onde | Pacote ou imagem | Licença | Para quê |
|---|---|---|---|
| npm (runtime) | `react`, `react-dom` | MIT | interface |
| npm (runtime) | `d3-force` | ISC | layout do grafo |
| npm (dev) | `vite`, `@vitejs/plugin-react` | MIT | build |
| npm (dev) | `typescript` | Apache-2.0 | checagem de tipos |
| npm (dev) | `vitest`, `@testing-library/react`, `jsdom` | MIT | testes de componente |
| npm (dev) | `@playwright/test` (baixa navegadores) | Apache-2.0 | testes ponta a ponta |
| Python | `cryptography` | Apache-2.0 / BSD | validar assinatura do token OIDC (RS256/ES256) |
| Docker | `quay.io/keycloak/keycloak` | Apache-2.0 | provedor OIDC local com WebAuthn |
| Docker | `caddy` | Apache-2.0 | TLS na rede local |

Nenhum serviço pago. Imagens Docker fixadas por digest, como as do CI.

## Invariantes propostos
- **INV-62** — Nenhuma rota de escrita aceita requisição sem sessão OIDC válida (assinatura, emissor, audiência, expiração) e token anti-CSRF que confere.
- **INV-63** — Revisão web só grava com `acr` de WebAuthn e `auth_time` ≤ 5 min; revisor gravado = `sub` do token; evento de auditoria igual ao do terminal.
- **INV-64** — A revisão web aplica exatamente o mesmo `check` (INV-57, INV-61) e o mesmo cálculo de duplicidade do terminal; um rascunho inválido nunca é mostrado para confirmação.
- **INV-65** — O servidor Python continua escutando só em loopback; acesso pela rede passa pelo proxy TLS.
- **INV-66** — Todo texto vindo de dados é renderizado como texto (nunca HTML); CSP sem `unsafe-inline` nem `unsafe-eval`; nenhum recurso externo.

## Ameaças novas (a detalhar no modelo de ameaças)
- **T42** — CSRF ou sequestro de sessão para confirmar medidas.
- **T43** — Agente ou extensão no navegador confirmando sozinho (equivalente web da T39). Controle: passkey com verificação do usuário por lote. Resíduo: quem tem o PIN e o dispositivo ainda pode confirmar sem ler.
- **T44** — XSS por texto de artigo (trecho, título) exibido na interface.
- **T45** — Cadeia de suprimentos npm (pacote comprometido no build).
- **T46** — Exposição na rede: proxy mal configurado expondo o servidor Python sem TLS.

## Critério de aceite proposto
1. Especificação, ADRs (framework; autenticação e presença humana) e ameaças aprovados antes do código.
2. Telas de consulta com testes de componente e ponta a ponta contra o servidor real.
3. Revisão web com testes de contrato e adversariais: sem sessão, sem CSRF, sem *step-up*, *step-up* velho e rascunho inválido são recusados.
4. Keycloak e Caddy sobem por `docker compose`, com configuração versionada e sem segredo no Git.
5. Gates atuais passam; CI ganha lint, testes e auditoria do front-end (`npm audit`, SBOM).
6. Documentação sincronizada; nada exposto à internet.

## Fora do escopo
Exposição pública na internet, edição de dados além da revisão de curadoria, contas para terceiros e integração com AgroShield.
