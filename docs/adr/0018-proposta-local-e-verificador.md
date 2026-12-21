# ADR-0018: proposta a parceiros fora do Git e verificador de dados sem importação

Data: 2026-12-21. Status: aceito pelo responsável (escolhas de 2026-12-21). Especificação: [partner-proposal.md](../specs/partner-proposal.md).

## Contexto
O projeto tem 338 cultivares com metadado de genótipo e nenhuma observação fenotípica. A Sprint 9 prepara o contato com UFRRJ, UENF, Embrapa e RIDESA, sem parceria presumida. O repositório é público, e dados de ensaio podem ser confidenciais.

## Decisão
1. Proposta, anexos e mensagens ficam em `propostas/`; dados recebidos ficariam em `dados-parceiros/`. As duas pastas são ignoradas pelo Git.
2. O repositório recebe só o modelo de dados v1 e o verificador `biogen partner check`, que não importa, não usa rede e não repete valores do arquivo.
3. O contexto de ensaio do modelo é o do gate de baseline. O verificador declara sempre que fenótipo sozinho não abre o gate.

## Alternativas rejeitadas
- **Versionar a proposta no repositório público**: exporia contatos e estratégia antes da conversa.
- **Importar direto para o inventário**: a observação atual exige publicação e não tem contexto de ensaio; dado privado exige acordo e armazenamento separado.
- **Planilha XLSX**: exigiria dependência nova.

## Consequências
- `propostas/` não entra no Git nem no `biogen backup`: a cópia é responsabilidade do responsável.
- A importação depende de acordo assinado e de nova especificação.
