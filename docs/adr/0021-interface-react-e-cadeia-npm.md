# ADR-0021: interface web em React/Vite e política para a cadeia npm

Data: 2026-12-24. Status: aceito pelo responsável (escolhas e autorização de 2026-12-24). Especificação: [web-interface.md](../specs/web-interface.md).

## Contexto
O painel da Sprint 7 é HTML estático sem script. O responsável pediu interface com consulta, revisão de curadoria e grafo interativo, e escolheu framework. A ADR-0007 exige ADR para dependência de runtime nova; o front-end traz uma cadeia npm inteira.

## Decisão
1. Front-end em `web/`: React 19, TypeScript, Vite; grafo com `d3-force`. O build vira arquivos estáticos entregues pelo servidor Python na mesma origem da API. Nenhum CDN.
2. Política npm:
   - versões **exatas** no `package.json` e `package-lock.json` versionado; instalação com `npm ci`;
   - só versão estável publicada há **≥ 7 dias** na data da fixação (quarentena contra pacote comprometido recém-publicado);
   - `ignore-scripts=true` no `.npmrc` (nenhum script de instalação roda); exceção registrada aqui quando um pacote exigir;
   - conferência de licença, repositório oficial e avisos (OSV e `npm audit`) antes de cada fixação; `npm audit` e SBOM no CI.
3. Runtime Python ganha `cryptography` (Apache-2.0 OR BSD-3-Clause), só para validar assinatura de token OIDC (ADR-0022). Alternativa rejeitada: implementar RSA/ECDSA à mão.

Fixação de 2026-12-24 (OSV sem avisos para todas):

| Pacote | Versão | Licença | Publicada |
|---|---|---|---|
| react, react-dom | 19.3.1 | MIT | 2026-10-14 |
| d3-force | 3.0.1 | ISC | 2026-11-03 |
| vite | 8.4.4 | MIT | 2026-12-15 |
| @vitejs/plugin-react | 6.3.1 | MIT | 2026-12-02 |
| typescript | 7.0.2 | Apache-2.0 | 2026-07-08 |
| vitest | 5.1.2 | MIT | 2026-11-25 |
| @testing-library/react | 16.3.3 | MIT | 2026-08-27 |
| jsdom | 29.1.1 | MIT | 2026-04-30 |
| @playwright/test | 1.66.0 | Apache-2.0 | 2026-12-10 |
| @types/react, @types/react-dom, @types/d3-force | 19.3.4, 19.3.0, 3.0.10 | MIT | — |
| cryptography (PyPI) | 51.0.1 | Apache-2.0 OR BSD-3-Clause | 2026-12-04 |

## Alternativas rejeitadas
- **HTML com JavaScript próprio**: menor superfície, mas o responsável escolheu framework.
- **Servidor Node para o front-end**: mais um processo e outra origem; o build estático basta.

## Consequências
- Nova ameaça de cadeia de suprimentos (T45), mitigada pela política acima; resíduo: dependências transitivas grandes (Vite, jsdom) entram no lock e precisam de auditoria contínua.
- Node passa a ser ferramenta de build e teste; o servidor em produção continua só Python. Versão mínima: a do `engines` mais exigente do lock; nesta máquina, Node 24.14.1.
- Ajuste de 2026-12-24 na instalação: jsdom 31.3.0 exige Node ≥ 24.15 (`engines`) e a máquina tem 24.14.1; fixado o jsdom 29.1.1, última versão que aceita Node 24.0+, também sem aviso no OSV. Atualizar o Node fica para o responsável; aí o jsdom pode subir pela mesma política.
