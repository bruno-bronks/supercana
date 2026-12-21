# Especificação — Proposta a parceiros e verificador de dados (Sprint 9)

Roadmap: "proposta a parceiros UFRRJ/UENF/Embrapa/RIDESA; nenhuma parceria presumida". Requisitos ligados: RF02, RF08, RNF01, RNF02. Lacuna que motiva a sprint: 338 cultivares com metadado de genótipo, 0 observações fenotípicas verificadas e 0 matrizes de marcadores ([decisão de baseline v2](../reports/baseline-decision-v2.md)).

Decisões do responsável (2026-12-21): pedir **dados já existentes e revisão científica** (sem ensaio novo); uma proposta base e um anexo por instituição; consultar só páginas oficiais, com termos genéricos; textos da proposta **fora do Git**, em `propostas/`, porque o repositório é público.

## Critério de aceite proposto
1. Proposta base e 4 anexos locais, com rascunho de mensagem para cada instituição. Nenhuma mensagem é enviada pelo sistema nem pelo assistente.
2. Todo número do projeto vem de relatório versionado. Toda afirmação sobre uma instituição tem URL oficial e data de consulta; o que não foi confirmado aparece como "a verificar". Nenhum texto afirma ou sugere parceria existente.
3. Modelo de dados v1 e verificador local: `biogen partner template` e `biogen partner check`, com testes. O verificador não grava dados, não usa rede e não repete valores do arquivo na saída.
4. Gates aprovados localmente ou no CI e documentação sincronizada.

## Modelo de dados v1 (CSV, uma medida por linha)
| Coluna | Obrigatória | Regra |
|---|---|---|
| `cultivar` | sim | nome ou código; precisa resolver como cultivar nomeada (INV-30) |
| `trait` | sim | `trait:biomass`, `trait:cellulose`, `trait:fiber`, `trait:hemicellulose`, `trait:lignin` ou `trait:sucrose` |
| `value` | sim | número finito ≥ 0; `%` até 100 e `g/kg` até 1000 |
| `unit` | sim | biomassa: `t/ha` ou `t/ha/yr`; composição: `%` ou `g/kg` |
| `basis` | sim | `dry` ou `fresh`; nada é convertido |
| `cycle` | sim | número do corte, inteiro ≥ 1 (1 = cana-planta, 2 = primeira soca) |
| `age_months` | sim | idade na colheita, em meses, > 0 |
| `irrigation` | sim | `yes`, `no` ou `partial` |
| `site` | sim | local; município e UF bastam, sem coordenadas |
| `year` | sim | ano da colheita, com 4 dígitos |
| `replicates` | sim | repetições, inteiro ≥ 1 |
| `trial` | sim | identificador do ensaio |
| `method` | sim | método analítico ou de pesagem |
| `standard_error` | não | número finito ≥ 0 |

As sete colunas de contexto são as de `baseline_gate.CONTEXT_FIELDS`. Coluna desconhecida invalida o arquivo: evita receber dado pessoal ou campo ignorado em silêncio.

Formato: UTF-8 (BOM aceito), separador `,` ou `;`. Com `;`, a vírgula decimal é aceita. Número com três casas depois de um único ponto num arquivo `;` (ex.: `1.234`) é recusado por ambiguidade com milhar. Até 5 MB e 20 000 linhas. Célula que começa com `=`, `+`, `-` ou `@` em campo de texto é recusada (fórmula de planilha).

## Verificador
`biogen partner template --out arquivo.csv` grava só o cabeçalho e nunca sobrescreve. `biogen partner check arquivo.csv` devolve JSON com `status` (`valid`/`invalid`), linhas, problemas (linha, coluna e motivo, sem o valor), grupos por característica, unidade e base, e distância ao gate:
- cultivares do grupo, quantas têm genótipo (metadado ENA) no inventário local, ensaios distintos e o mínimo do protocolo;
- lembrete fixo de que o gate também exige matriz de marcadores e publicações: dado de parceiro sozinho **não** abre o gate.

O arquivo não é importado. Importar dado privado de parceiro exige acordo assinado, armazenamento separado (docs/data.md) e uma nova especificação.

## Invariantes
- **INV-54** — A verificação não altera nenhuma base e nem a saída nem a trilha repetem o conteúdo das células, salvo os enumerados fixos de `trait`, `unit` e `basis` já validados.
- **INV-55** — Arquivo `valid` ⇒ toda linha tem cultivar nomeada, valor finito, unidade e base permitidas e os sete campos de contexto do gate.

## Ameaça
T37: dado confidencial de parceiro vazar pelo repositório público, pela trilha ou pela saída; planilha hostil (fórmula, tamanho). Controles: `propostas/` e `dados-parceiros/` no `.gitignore`, saída sem valores, trilha só com hash e contagens, limites de tamanho.

## Fora do escopo
Envio de mensagens, assinatura de acordo, importação de dados, ensaio de campo, orçamento de fomento e parecer jurídico.
