# ADR-0024: esquema de observação v2 (método analítico e tecido) e gate v3

Data: 2026-12-28. Status: aceito pelo responsável (aprovação da especificação em 2026-12-28). Especificação: [observation-schema-v2.md](../specs/observation-schema-v2.md).

## Contexto
A revisão científica da Sprint 6 apontou que o grupo de celulose não registra o método analítico (R-17) e que a publicação é tratada como fonte independente mesmo quando duas publicações descrevem o mesmo ensaio (R-18). A curadoria da Sprint 10 deixou a folha de PMC6796448 de fora por falta de tecido. Em 2026-12-27 o responsável manteve a glucana fora, em parte por esse motivo.

## Decisão
1. Dois campos controlados em cada observação curada: `method_class` (7 classes: `plot-harvest`, `component-sum`, `model-estimate` para biomassa; `two-stage-acid`, `detergent`, `nir-prediction` para composição; `other` para todas) e `tissue` (`aboveground`, `stalk`, `leaf`, `other`). `method` continua como descrição literal.
2. Os campos novos **não entram no hash de conteúdo**: classificam a mesma medida. Os 87 registros mantêm o hash, e uma medida rascunhada de novo em v2 continua reconhecida como já gravada.
3. Rascunho sem os campos continua válido no `check`, mas não é gravado: a revisão (terminal e web) exige os dois.
4. Registros antigos são classificados por um arquivo versionado de decisões humanas (`data/curation/classification-v2.jsonl`), aplicado por `biogen curation classify`, que só preenche campos nulos e audita `curation.classified`.
5. Gate v3, nova versão: grupo = (característica, unidade, base, tecido, classe de método); alvos primários só com classes medidas; publicações do mesmo ensaio (local, ano e identificador) contam como uma fonte. Limites numéricos inalterados.

## Alternativas rejeitadas
- **Classes dentro do texto de `method`**: não validável por máquina.
- **Campos novos no hash**: mudaria o hash dos 87 registros e quebraria o reconhecimento de duplicidade entre rascunhos v1 e v2.
- **Reclassificar os 87 pela revisão linha a linha**: são 3 métodos; a decisão humana é por método, registrada uma vez.
- **Somar métodos de composição diferentes num grupo com aviso**: o gate trataria como comparáveis medidas que podem não ser (R-17).

## Consequências
- Invariantes INV-67 a INV-70. Os rascunhos v1 guardados em `var/curation/drafts` precisam dos campos novos antes da revisão.
- O gate fica mais exigente (grupos menores); com os dados de hoje a decisão continua "não treinar".