# ADR-0022: login OIDC local e passkey para revisar no navegador

Data: 2026-12-24. Status: aceito pelo responsável (aprovação da especificação em 2026-12-24). Especificação: [web-interface.md](../specs/web-interface.md).

## Contexto
A revisão de curadoria exige confirmação humana (INV-56). No terminal, o controle é ser interativo (T39), um controle de processo. No navegador, um clique pode vir de script, extensão ou agente. O responsável quer revisar pela interface, na rede local.

## Decisão
1. **Login** por OIDC (fluxo de código com PKCE) contra **Keycloak local** em Docker. Nenhum dado de identidade sai da máquina.
2. **Sessão** no servidor Python: cookie `HttpOnly`, `Secure`, `SameSite=Strict`, identificador aleatório de 256 bits, expiração curta; token anti-CSRF por sessão exigido em toda escrita.
3. **Presença humana:** antes de cada lote de revisão, *step-up* com passkey (WebAuthn com verificação do usuário: PIN ou biometria). O servidor só grava se o token tiver `acr` de WebAuthn e `auth_time` de no máximo 5 minutos. Revisor gravado = `sub` do token.
4. **Mesmas regras do terminal:** o lote passa pelo mesmo `check` e pelo mesmo controle de duplicidade, e gera o mesmo evento de auditoria (`curation.reviewed`, com canal `web`).
5. **TLS** por Caddy em Docker na rede local; o servidor Python continua só em loopback.

## Alternativas rejeitadas
- **Só login com senha**: não prova presença no momento da confirmação.
- **Provedor externo (GitHub, Google)**: envia identidade para fora; contraria o processamento local.
- **WebAuthn implementado no servidor Python**: exige parser CBOR e verificação de atestado próprios; o Keycloak já implementa e é auditado.

## Consequências
- Ameaças novas T42 (CSRF/sessão), T43 (agente no navegador), T46 (exposição de rede). T43 tem resíduo: quem tem o dispositivo e o PIN pode confirmar sem ler, como no terminal.
- A revisão web é controle mais forte que o terminal para presença humana; a revisão por terminal continua válida.
