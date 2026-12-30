# ADR-0027: mapeamento, verificação e importação de conjuntos abertos

Data: 2026-12-30. Status: aceito pelo responsável. A implementação foi autorizada em 2026-12-30 ("pode enviar e iniciar a etapa 2"). Especificação: [open-dataset-import.md](../specs/open-dataset-import.md), etapas B e C. Antecede esta decisão a ADR-0026 (manifesto e registro).

## Contexto
A spec fixou o essencial:
- revisão por mapeamento mais amostra de 20 linhas;
- recusa de `across-env`;
- `plot` agregado por clone e ensaio;
- importação atômica.

Faltava decidir como a máquina confere cada linha e como garantir que a importação aconteça só depois de alguém ler a amostra. A implementação também revelou duas brechas: o classificador de cultivar aceita qualquer frase como nome, e a conferência "valor no trecho" da curadoria, feita para prosa, não reconhece números entre vírgulas de um CSV.

## Decisão (etapa 2a)
1. **Mapeamento (`mapping.json`):**
   - aponta um arquivo de fenótipo registrado e um arquivo de documentação (`doc_file`), também do manifesto;
   - declara delimitador (`,`, `;` ou tabulação), coluna da cultivar, `value_kind` e uma entrada por característica (até 20);
   - cada um dos 7 campos de contexto é nulo, uma coluna, ou uma constante com trecho;
   - características, unidades, bases, classe e tecido seguem as mesmas regras do inventário (INV-67, INV-72) e o escopo da curadoria.
2. **Documentação conferida:** o trecho de cada característica e de cada constante tem de aparecer literalmente (espaços colapsados) no arquivo de documentação registrado. O assistente pode rascunhar o mapeamento, mas não inventar a definição de uma coluna.
3. **Recusa de `across-env` (INV-75):**
   - o tipo declarado `across-env` é recusado;
   - também é recusada a entrada cuja coluna, método ou trecho fale em BLUP, BLUE, valor genotípico, média ajustada ou LS-mean (`across-env` disfarçado).
4. **Leitura conferida:**
   - o arquivo é lido uma vez, e o SHA-256 é conferido nos mesmos bytes que serão interpretados (INV-73);
   - só UTF-8 estrito, BOM removido, byte nulo recusado;
   - até 1.000.000 de linhas, 64 KB por linha e 2.000 caracteres por campo;
   - cada linha física é um registro: campo entre aspas que atravessa linhas não é aceito.
5. **Quarentena por linha, com motivo:**
   - número de colunas diferente do cabeçalho;
   - campo longo demais;
   - cultivar não identificada;
   - contexto inválido;
   - ambiente ausente;
   - valor ausente, não numérico ou fora da faixa da unidade;
   - parcelas demais para caber no trecho (2.000 caracteres).
6. **Cultivar de conjunto:**
   - além de ser `NAMED` no classificador, a célula precisa parecer código de clone: ter dígito, até 3 palavras e até 40 caracteres;
   - motivo: sem revisão linha a linha, uma frase qualquer (até uma instrução) passaria como cultivar;
   - custo: nomes sem dígito (variedades antigas como "Badila") vão para a quarentena.
7. **Valor no trecho (INV-74):** o valor gravado tem de ser igual, em decimal, a uma célula inteira da linha literal, nunca a parte de um número. A vírgula decimal só é aceita quando o delimitador não é a vírgula.
8. **Observação montada:**
   - `publication` é o id do conjunto;
   - `locator` é `arquivo:linha N`, ou `arquivo:linhas N, M` na média de parcelas;
   - `excerpt` é a linha literal, ou as linhas das parcelas;
   - `environment` junta local, ano e ensaio;
   - `header_excerpt` é o cabeçalho; `context_excerpt` é o cabeçalho mais os trechos das constantes; `unit_excerpt` é o trecho da característica;
   - `source_sha256` é o hash do arquivo, e `drafted_by` é `dataset`.
9. **Média de parcelas:**
   - chave: clone, mais os 7 campos de contexto;
   - valor: média arredondada a 6 casas, com `replicates` = número de parcelas;
   - em `entry-mean`, `replicates` vem do mapeamento e é obrigatório.
10. **Amostra e trava da importação:**
    - `dataset check` sorteia até 20 registros com semente igual aos primeiros 64 bits do SHA-256 do mapeamento, e mostra cada um ao lado da linha literal;
    - o hash da amostra cobre também o hash do mapeamento;
    - `dataset import` exige `--reviewer humano` e `--sample-sha256` igual ao recalculado. Se o mapeamento ou os arquivos mudarem, é preciso rodar o `check` e ler de novo.
11. **Gravação (INV-76):**
    - um lote atômico por `add_curated`, com `review_scope = mapping`;
    - o hash de conteúdo é o da curadoria, então reimportar grava 0, e nada de outra fonte é tocado;
    - auditoria `dataset.imported`, com hashes do manifesto, do mapeamento e dos arquivos, mais as contagens.

## Alternativas rejeitadas
- **Reusar `curation.value_in`:** feita para prosa, ela não reconhece número entre vírgulas.
- **Confiar só no classificador de cultivar:** ele aceita frases inteiras.
- **Amostra sem trava:** nada impediria importar sem ter rodado o `check`.
- **Ler CSV com campos multilinha:** a linha deixaria de ser a unidade citável do trecho.

## Consequências
- **Invariantes:** INV-74, INV-75 e INV-76 com testes.
- **Correção da spec:** a tabela de ameaças citava uma exportação CSV que escaparia fórmulas, mas o projeto não tem exportação CSV (`export.py` só gera JSON). O controle foi registrado como "não aplicável hoje; exigência para qualquer exportação CSV futura".
- **Etapa 2b:** traz o `dataset fetch` com allowlist (INV-77).
- **Dados reais:** nenhum conjunto real foi importado.
