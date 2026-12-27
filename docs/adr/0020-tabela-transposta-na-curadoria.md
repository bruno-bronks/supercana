# ADR-0020: tabela transposta na curadoria

Data: 2026-12-23. Status: aceito pelo responsável (escolha de 2026-12-23: "Liberar PMC6796448"). Especificação: [published-phenotype-curation.md](../specs/published-phenotype-curation.md).

## Contexto
O `check` da ADR-0019 exige cultivar e valor no mesmo trecho literal. Em tabelas transpostas, as cultivares são colunas e as características são linhas, então a cultivar fica só no cabeçalho e nenhuma linha passa. Em quatro rodadas de busca, o melhor artigo de composição encontrado (PMC6796448: fibra em % da matéria seca para 6 cultivares com genótipo) usa esse formato.

## Decisão
1. O rascunho ganha o campo opcional `header_excerpt`: a linha literal do cabeçalho da tabela.
2. Com ele preenchido, o `check` confere por máquina o alinhamento da coluna: a célula do cabeçalho na posição *i* nomeia a cultivar, e só ela; a célula do `excerpt` na posição *i* contém o valor; o cabeçalho é o último antes da linha, a até 50 linhas, sem título de tabela no meio (INV-61).
3. O campo é gravado no inventário. O hash da observação curada só o inclui quando preenchido, para que as observações já gravadas mantenham o hash e o controle de duplicidade do `review` continue valendo.
4. A confirmação humana continua obrigatória.

## Alternativas rejeitadas
- **Aceitar qualquer cabeçalho no texto, sem conferir a coluna**: deixaria o alinhamento só com a revisão humana, como hoje; a conferência por posição é barata e pega coluna trocada.
- **Reescrever a tabela transposta no `text`**: muda o texto normalizado e quebraria a regra de trecho literal.
- **Exigir `header_excerpt` em todo rascunho**: invalidaria os rascunhos já revisados.

## Consequências
- Nova ameaça T41 (cabeçalho de outra tabela ou coluna errada), coberta por INV-61 e pela revisão humana.
- Glucana não é registrada como celulose: o artigo mede glucana; a equivalência fica para decisão humana separada.
- Decisão do responsável (2026-12-27): **manter fora**. A glucana de PMC6796448 não é registrada como celulose nem como característica própria. Motivos apresentados: a glucana medida pode incluir glucanos não celulósicos (conhecimento geral, não verificado nas fontes do repositório) e o grupo de celulose ainda não registra o método analítico (revisão R-17). Sem efeito no gate v2: mesmo registrada, seriam 6 cultivares com genótipo de 1 publicação, contra 30 cultivares e 3 publicações exigidas.
- Tabelas com células mescladas podem desalinhar posições; nesse caso o `check` recusa ou a revisão humana pega.
