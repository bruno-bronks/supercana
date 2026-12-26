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

## Telas
- **Busca:** texto livre, filtros (genótipo, característica, programa), paginação.
- **Cultivar:** metadados ENA e medidas verificadas. Etapa 3 (2026-12-24): a API `/v1/cultivars/{key}` entrega as medidas agregadas por característica, unidade e base (n), sem trecho, fonte, contexto ou revisor; a tela mostra só isso e diz que o restante está no inventário local. Expor o trecho exige mudar o contrato da API (decisão pendente).
- **Grafo:** desenho interativo; clique abre a entidade e as evidências.
- **Lacunas e gate:** decisão do gate v2 com as razões, grupos e contagens.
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
