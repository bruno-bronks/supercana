# Especificação — matrizes de marcadores e painel comum entre fontes

- **Estado:** decisões tomadas pelo responsável em 2026-12-30: dosagem declarada, painel por mesma referência e posição, identidade por mesmo conjunto ou evidência humana, e limites usuais. Implementação autorizada no mesmo dia (Sprint 15). **Etapa 1 concluída em 2026-12-30:** mapeamento, `markers check`, `markers import`, QC e tabelas `marker_panel` e `marker_clone` (ADR-0029, INV-78, INV-79 e INV-82). **Etapa 2a concluída em 2026-12-30:** `markers link`, tabela `identity_link`, gate v5 com o check `panel` e relatório (ADR-0030, INV-80 e INV-81). **Etapa 2b concluída em 2026-12-31:** snapshot da API, tela web do gate e relatório real [baseline-decision-v5.md](../reports/baseline-decision-v5.md). Nenhuma matriz real foi lida.
- **Base:**
  - revisão científica R-15 ([scientific-review-sprint6.md](../reports/scientific-review-sprint6.md)): "marcadores" não estava definido. Faltavam fonte, pipeline, tratamento da dosagem em poliploide, limite de faltantes e a ligação entre o material sequenciado e o clone fenotipado;
  - gate v4 ([baseline-gate-v4.md](baseline-gate-v4.md), "Dependências antes de qualquer treino"): o leave-one-source-out exige um painel comum entre fontes;
  - importação de conjuntos abertos ([open-dataset-import.md](open-dataset-import.md), ADR-0026 a ADR-0028): manifesto, licença, hash e download.
- **Fora do escopo:**
  - chamar variantes a partir de leituras (ENA/SRA): exige baixar leituras e um pipeline revisado, fora do orçamento local;
  - converter posições entre referências (liftover);
  - imputação de faltantes;
  - presença/ausência (DArT dominante, por exemplo) nesta versão;
  - planilhas `.xlsx`, VCF e formatos binários;
  - treino.

## Problema
O gate conta uma cultivar como "marcada" quando a chave dela está num conjunto `markers`. Hoje esse conjunto está sempre vazio, e mesmo que não estivesse, há três falhas:
1. **Dosagem:** cana comercial é poliploide e aneuploide (docs/science.md). Uma matriz 0/1/2 de diploide não descreve o dado, e matrizes de fontes diferentes podem contar alelos diferentes.
2. **Comparabilidade:** o leave-one-source-out treina numa fonte e testa em outra. Se as fontes usam plataformas diferentes (GBS, captura, chip) e referências diferentes, os marcadores não se cruzam, e a validação não existe.
3. **Identidade:** nome igual não garante material igual. "SP80-3280" de um banco de germoplasma pode não ser o clone medido num ensaio (R-15).

## Princípios
1. **Só dado aberto e registrado.** A matriz vem de um arquivo de genótipo de um conjunto registrado (INV-73): licença da lista fechada, SHA-256 conferido. Nada de genoma restrito.
2. **Nada é inferido.** Ploidia, referência, alelo contado e códigos de faltante vêm do mapeamento e são justificados por trecho literal da documentação registrada.
3. **Limites pré-registrados.** Os números abaixo foram fixados antes de qualquer matriz ser lida. Até 2026-12-30, só nome, tamanho e MD5 de um arquivo de genótipo (USDA-ARS) foram vistos; o conteúdo, não.
4. **Arquivo é dado não confiável.** Nenhum texto da matriz vira instrução.

## Etapa A — mapeamento da matriz e controle de qualidade
Um arquivo versionado, `data/datasets/<id>/markers.json`, escrito pelo responsável ou rascunhado pelo assistente, para um arquivo de papel `genotype` do manifesto.

**O que ele declara:**
- **formato:** tabela de texto (CSV ou TSV, UTF-8), uma linha por marcador e uma coluna por amostra, como o formato de dosagem do GWASpoly;
- **colunas do marcador:** identificador, cromossomo, posição (inteiro ≥ 1), alelo de referência e alelo alternativo;
- **referência:** nome e versão exata do genoma (ex.: R570 com a versão do assembly), com trecho literal da documentação;
- **ploidia:** inteiro de 2 a 20, com trecho literal. A dosagem de cada célula é um inteiro de 0 até a ploidia;
- **alelo contado:** `alt` ou `ref`, com trecho literal. Na importação, tudo é convertido para dose do alelo alternativo;
- **códigos de faltante:** lista fechada declarada (ex.: `NA`, vazio);
- **amostra → clone:** como o nome de cada coluna de amostra vira cultivar. Pode ser o próprio nome da coluna ou uma tabela de amostras do manifesto (arquivo, coluna da amostra, coluna do clone).

**Comando `biogen markers check --mapping`.** Não grava nada. Ele:
- confere o arquivo pelo hash registrado (INV-73);
- confere os trechos na documentação registrada;
- lê a matriz com os limites de tamanho: 50 MB por arquivo, até 200.000 marcadores, até 5.000 amostras e 64 KB por linha;
- recusa célula fora de 0..ploidia que não seja código de faltante;
- classifica cada amostra: cultivar não reconhecida, ou célula que não parece código de clone (mesma regra da ADR-0027), vai para quarentena, com motivo;
- recusa amostras duplicadas do mesmo clone, a menos que o mapeamento declare a regra (ver decisões em aberto: nesta versão, duplicata vai para quarentena);
- aplica o controle de qualidade pré-registrado, na ordem: (1) marcadores com faltantes > 20%; (2) clones com faltantes > 20% nos marcadores restantes; (3) marcadores com frequência do alelo menor < 0,05, calculada pela fração de dose (dose ÷ ploidia) nos clones restantes;
- relata contagens antes e depois de cada filtro, motivos de quarentena e uma amostra de 20 marcadores e 20 clones, sorteada com semente fixa (como na ADR-0027).

**Comando `biogen markers import --mapping --reviewer humano --sample-sha256`.** Exige revisor humano e o hash da amostra mostrada pelo `check`. Ele grava:
- a matriz filtrada, em formato canônico (TSV com marcadores ordenados por referência, cromossomo e posição, e dose do alelo alternativo), em `var/markers/<slug do conjunto>/<sha256>.tsv`. É derivada e reprodutível a partir do arquivo registrado e do mapeamento; fica fora do Git e do backup;
- no inventário, a tabela `marker_panel` (conjunto, arquivo, referência, ploidia, número de marcadores e de clones, SHA-256 da matriz canônica, SHA-256 do mapeamento, versão do protocolo de QC) e a tabela `marker_clone` (painel, chave da cultivar, id da amostra, fração de faltantes);
- auditoria `markers.imported`, com hashes e contagens.

Reimportar o mesmo mapeamento é idempotente. Um mapeamento diferente para o mesmo arquivo gera outro painel; o antigo nunca é sobrescrito.

## Etapa B — identidade entre clone genotipado e clone fenotipado
Uma cultivar só conta como **marcada** para uma observação se houver um **vínculo de identidade** entre a observação e uma linha de `marker_clone`.

- **Vínculo automático (mesmo conjunto):** a observação vem do mesmo conjunto registrado do painel (`publication` = id do conjunto) e a chave da cultivar é a mesma. O pressuposto é que um conjunto descreve um só material. Se a documentação disser o contrário, o mapeamento declara e o vínculo automático não vale.
- **Vínculo por evidência (fontes diferentes):** arquivo versionado `data/identity/links.jsonl`, uma linha por vínculo, com:
  - fonte da observação (publicação ou conjunto) e chave da cultivar;
  - painel e id da amostra;
  - trecho literal que liga os dois materiais, tirado de um texto guardado (camada bruta da curadoria) ou de um arquivo registrado de conjunto, e o localizador do trecho;
  - `reviewer` = `humano` e data AAAA-MM-DD.

  O trecho é conferido contra o texto guardado, como na curadoria. Exemplos de evidência aceitável: o artigo diz que os clones foram genotipados no estudo X; o conjunto lista a mesma procedência (banco, número de acesso). Nome igual, sozinho, não é evidência.
- **Comando `biogen markers link --file`:** valida e grava os vínculos de uma vez (lote atômico), audita `markers.linked`.

## Etapa C — gate v5: painel comum
O gate passa à versão 5. Os limites e as regras da v4 continuam iguais. Mudam a entrada de marcadores e um check novo.

- **Marcada (v5):** cultivar elegível do grupo com vínculo de identidade (Etapa B) para alguma observação verificada do grupo. O conjunto `markers` de chaves soltas deixa de existir.
- **Check novo `panel`:** para o grupo, junta os painéis ligados às cultivares marcadas.
  - Todos têm de usar a **mesma referência** (nome e versão). Referências diferentes reprovam o check.
  - Marcador comum = mesmo cromossomo, posição, alelo de referência e alelo alternativo. Alelos invertidos contam como marcadores diferentes (sem reorientação).
  - O número de marcadores comuns a **todos** os painéis do grupo, depois do QC de cada painel, tem de ser ≥ **1.000**.
  - Com um painel só, o check conta os marcadores dele. O check de fontes (≥ 3) continua exigindo independência.
- **Elegível (v5):** genótipo ENA **ou** cultivar com vínculo de identidade. A regra da v4 ("linha na matriz de marcadores") fica mais estrita: linha sem vínculo não torna ninguém elegível.
- **Relatório:** por grupo, a referência, o número de painéis, o número de marcadores comuns e o motivo de reprovação do `panel`.
- **Declaração de pré-registro:** a v5 é decidida em 2026-12-30, antes de qualquer matriz ser lida. A decisão de hoje continua **não treinar**: há 0 painéis.

## Limites pré-registrados (decisão 4)
| Limite | Valor |
|---|---|
| faltantes por marcador | ≤ 20% |
| faltantes por clone (após o filtro de marcadores) | ≤ 20% |
| frequência do alelo menor (pela fração de dose) | ≥ 0,05 |
| marcadores comuns a todos os painéis do grupo | ≥ 1.000 |
| ploidia declarada | 2 a 20 |
| tamanho | 50 MB por arquivo, 200.000 marcadores, 5.000 amostras, 64 KB por linha |

Esses números são valores usuais em genômica de plantas, propostos sem referência bibliográfica citada aqui. Mudá-los exige nova versão do protocolo, antes de ver dados.

## Segurança (ameaças e controles)
| Ameaça | Controle |
|---|---|
| matriz trocada depois do registro | SHA-256 conferido em cada comando; matriz canônica com hash próprio |
| identidade forjada pelo nome | vínculo só por mesmo conjunto ou trecho literal conferido, com revisor humano |
| painel inflado misturando referências | check `panel` exige referência idêntica; sem liftover |
| dosagem mal declarada | ploidia, alelo contado e referência exigem trecho literal da documentação |
| matriz gigante | limites de arquivo, marcadores, amostras e linha |
| injeção de instruções em nomes de amostra | nome é dado; amostra que não parece código vai para quarentena |
| genoma restrito | só arquivo de conjunto registrado com licença aberta |

## Invariantes
- **INV-78:** toda matriz importada vem de um arquivo de genótipo registrado (INV-73), com ploidia, referência e alelo contado justificados por trecho literal, e toda dose está em 0..ploidia.
- **INV-79:** o controle de qualidade aplica os limites pré-registrados, na ordem fixa, e é determinístico: a mesma entrada dá a mesma matriz canônica e o mesmo hash.
- **INV-80:** uma cultivar só é marcada com vínculo de identidade: mesmo conjunto ou evidência literal conferida com revisor humano. Nome igual sozinho nunca basta.
- **INV-81:** no gate v5, o check `panel` só passa com referência idêntica em todos os painéis do grupo e ≥ 1.000 marcadores comuns após o QC.
- **INV-82:** importar e vincular são atômicos e idempotentes, nunca sobrescrevem painel ou vínculo existente, e nunca alteram observações.

## Conjuntos candidatos
| Conjunto | Situação |
|---|---|
| USDA-ARS, 397 acessos (DOI 10.15482/USDA.ADC/32806406.v1), CC0 | só genótipo (`5391_Genotype_Dosage_GWASpoly.csv`, 4,5 MB, MD5 publicado). Formato, ploidia e referência a conferir pela documentação quando o arquivo for baixado. Sem fenótipo no conjunto: só vale com vínculo por evidência |
| LSU AgCenter e USDA-ARS Houma (DOI 10.1002/tpg2.20545), 567 clones e 20.451 SNPs | licença ainda não conferida (página deu 403). Traz TCH e fibra: genótipo e fenótipo no mesmo conjunto dariam vínculo automático |

## Testes (TDD)
- **Unidade e propriedade:**
  - validação do mapeamento (ploidia, referência, alelo contado, trechos);
  - leitura da matriz e conversão para dose do alelo alternativo;
  - QC na ordem fixa, com contagens; determinismo da matriz canônica (propriedade: ordem das linhas e das colunas não muda o hash);
  - vínculo automático e por evidência; recusa de vínculo só por nome;
  - check `panel`: referências diferentes, alelos invertidos, interseção abaixo e acima de 1.000.
- **Contrato:** `markers check|import|link` (saída JSON, códigos de saída, auditoria), com matriz sintética pequena.
- **Adversariais:** dose acima da ploidia, matriz trocada, nome de amostra com instrução, vínculo com trecho ausente da fonte, referência com versão diferente por um caractere.
- **Integração:** importar painel e vínculos sintéticos altera só os grupos certos do gate v5.
- **Mutação:** nos módulos novos.

## Entregas (duas etapas, uma sprint)
1. **Etapa 1:** mapeamento, `markers check` e `markers import`, QC, tabelas `marker_panel` e `marker_clone`, ADR.
2. **Etapa 2:** vínculos de identidade (`markers link`), gate v5 com o check `panel`, relatório, tela web do gate e documentação sincronizada.

O primeiro uso real só acontece depois da sprint, com um conjunto cuja licença o responsável conferiu.

## Decisões do responsável (2026-12-30)
1. **Representação:** dosagem inteira com ploidia declarada, convertida para dose do alelo alternativo. Presença/ausência fica fora desta versão.
2. **Painel comum:** mesma referência (nome e versão), cromossomo, posição e alelos. Sem liftover.
3. **Identidade:** automática quando genótipo e fenótipo vêm do mesmo conjunto; entre fontes, só com evidência literal e revisor humano.
4. **Limites:** faltantes ≤ 20% por marcador e por clone, frequência do alelo menor ≥ 0,05 e ≥ 1.000 marcadores comuns.

## Pontos ainda em aberto (não bloqueiam a etapa 1)
- **Amostras repetidas do mesmo clone:** nesta versão vão para quarentena. Se um conjunto real tiver réplicas técnicas, uma regra (ex.: manter a de menos faltantes) exige revisão desta spec.
- **Aneuploidia por cromossomo:** a ploidia é única por matriz. Dosagem com ploidia variável por cromossomo exigiria nova versão.
