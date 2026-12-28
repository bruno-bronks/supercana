# Registro de curadoria — Sprint 10 (2026-12-21)

Fluxo: [specs/published-phenotype-curation.md](../specs/published-phenotype-curation.md); ADR-0019. Escopo: biomassa e composição (fibra, celulose, hemicelulose, lignina). Nenhum número deste registro foi importado: o inventário tem **0 observações** até o responsável rodar `biogen curation review`.

## Fontes coletadas (Europe PMC, acesso aberto, licença `cc*`)
Textos completos guardados na camada bruta local (`data/raw/europepmc/`, fora do Git) e registrados no inventário. Hash do bruto pelos 12 primeiros caracteres.

| DOI | PMCID | Licença | Bruto | Decisão |
|---|---|---|---|---|
| 10.1186/s12870-024-04885-0 | PMC10949791 | cc by | bc12f1ff9cbe | Rascunhado: 80 linhas (40 de biomassa seca, 40 de fibra) |
| 10.1016/j.vas.2026.100925 | PMC13756600 | cc by-nc | 50c598abf697 | Nada rascunhado: lignina expressa em relação à FDN, não à matéria seca; brix e pol são sacarose, fora do escopo |
| 10.1038/s41598-018-38316-6 | PMC6370852 | cc by | bbe572810e8e | Nada rascunhado: só resumos de população, em g por touceira |
| 10.3390/plants14050654 | PMC11901777 | cc by | dfe8f7b90ebf | Nada rascunhado: valores só em figura, em kg por amostra |
| 10.3390/plants14243717 | PMC12736929 | cc by | 0f372c6f2033 | Nada rascunhado: valores só em figuras |

Valor lido de figura não entra: o `check` exige que o número esteja escrito no trecho literal.

## Rascunhos (fora do Git, em `var/curation/drafts/`)
| Arquivo | Linhas | `check` | SHA-256 (12) |
|---|---|---|---|
| PMC10949791-biomassa.jsonl | 40 | valid, 0 problemas | 72830b86163e |
| PMC10949791-fibra.jsonl | 40 | valid, 0 problemas | c2db4360d157 |

- **Biomassa:** `trait:biomass`, t/ha, base `dry`, da Tabela 3 (colunas TDM (t/ha) de planta e de soca), 20 materiais × 2 ciclos.
- **Fibra:** `trait:fiber`, %, base `fresh`, das colunas Fibre (%) da mesma tabela. A base é fresca porque o denominador é o peso fresco da cana.
- **Contexto:** `cycle` 1 (planta) ou 2 (soca), idade 10 meses, irrigação `partial` (sequeiro com três irrigações de salvamento), local "Karnal, Haryana, India", 3 repetições, ensaio "ICAR-SBI Karnal energy cane trial"; `context_excerpt` com 5 trechos literais. `year` fica nulo porque o artigo não deixa claro o ano da colheita.
- Conferência manual por amostragem: três linhas da tabela (linhas 87, 93 e 106 do texto normalizado) bateram com o rascunho.

## Pontos para o revisor
- As médias do texto não batem com a Tabela 3. O texto dá 38,20 e 43,63 para o tipo I; a tabela dá 38,20 e 42,64 para o tipo I e 43,63 e 49,58 para o tipo II. O rascunho usa só os valores por material da tabela.
- SBIEC 13008, soca: TDM 18,77 t/ha com TDM 30,18%. Conferir na tabela antes de confirmar.
- O ano da colheita é ambíguo no artigo; ficou nulo.

## Revisão humana (2026-12-22)
O responsável revisou o rascunho de biomassa com `biogen curation review` (revisor `BB`) e confirmou as 40 linhas; o inventário passou a ter 40 observações verificadas (`trait:biomass`, t/ha, base seca; 20 cultivares × planta e soca). O rascunho de fibra não foi gravado. Na Sprint 12 as 87 medidas gravadas receberam classe do método e tecido pelo arquivo versionado `data/curation/classification-v2.jsonl` (decisões do responsável em 2026-12-28; ADR-0024), sem mudar valor, trecho, hash nem revisor.

`biogen baseline assess` (entradas `8283418002c1…`): decisão **não treinar**. As 40 linhas formam o grupo `trait:biomass (t/ha, dry)`, que não é alvo do protocolo v2 (o alvo é t/ha/ano; converter exigiria dividir pela idade, e a curadoria só aceita números escritos); 0 elegíveis, porque nenhuma das 20 cultivares tem genótipo; 0 com contexto completo, porque o ano é nulo.

## Segunda rodada (2026-12-22)
Busca dirigida às 338 cultivares com genótipo no inventário. 9 artigos coletados (todos `cc*`); em cada texto, contagem das cultivares com genótipo pela mesma regra de tokens do `check`.

| DOI | PMCID | Cultivares com genótipo em tabela | Decisão |
|---|---|---|---|
| 10.1111/ppl.13221 | PMC8247395 | 5 (KQ228, MQ239, Q208, Q240, QN66-2008) | Rascunhado: 40 linhas de TDM na colheita (t/ha, seca), 20 genótipos × sequeiro e irrigado |
| 10.3389/fpls.2025.1643469 | PMC12611886 | 0 | 397 clones da coleção mundial, com fibra; valores por clone só em material suplementar |
| 10.3389/fpls.2025.1684712 | PMC12699327 | 0 | 223 acessos de *Erianthus*; valores por clone só em material suplementar |
| 10.3390/plants15213464 | PMC13766167 | 4 | Nada no escopo: tabelas de qualidade de caldo e antioxidantes |
| 10.3390/biology15010075 | PMC12784760 | 1 | Não rascunhado: uma cultivar com genótipo |
| 10.3389/fpls.2019.00406 | PMC6460046 | 0 em tabela | Não rascunhado |
| 10.3389/fpls.2026.1923174 | PMC13656251 | 0 | Não rascunhado |
| 10.3389/fgene.2025.1611863 | PMC12267045 | 0 | Não rascunhado |
| 10.1038/s41598-025-34232-8 | PMC12858979 | 0 | Não rascunhado (licença cc by-nc-nd) |

PMC8247395 (`var/curation/drafts/PMC8247395-biomassa.jsonl`, `check` válido em 40/40):
- Contexto: Brandon, Queensland; cana-planta 2013–2014; colheita em 12/5/2014; 3 repetições; irrigação `partial` no sequeiro (uma irrigação de salvamento em 6/1/2014) e `yes` no irrigado.
- `age_months` fica nulo: o artigo dá plantio em junho de 2013 e colheita em 12/5/2014, mas não escreve a idade. Calcular a idade pelas datas seria inferência.
- Conferência: quatro genótipos batem com as linhas da Tabela 2; mínimos e máximos por tratamento batem com o texto (12,03–27,05 t/ha em sequeiro, 33,34–56,15 t/ha irrigado).

## Efeito no gate de baseline
Dos 20 materiais do artigo, só CO0238 e COS767 aparecem no inventário ENA, e só como metadado de amostra, sem genótipo. Confirmar essas 80 linhas não abre o gate v2 (≥ 30 cultivares com genótipo, fenótipo, contexto e marcadores em ≥ 3 publicações). O valor desta curadoria é exercitar o fluxo e começar a base fenotípica com fonte.

## Revisão de PMC8247395 (2026-12-23)
O responsável confirmou as 40 linhas (revisor `BB`). Inventário regenerado: 80 observações curadas e verificadas, todas `trait:biomass (t/ha, dry)`, em 2 publicações; 5 cultivares com genótipo passam a ter fenótipo (KQ228, MQ239, Q208, Q240, QN66-2008).
- Gate v2 (entradas `5b5fb416c0f0…`): **não treinar**. O grupo t/ha por corte não é o alvo t/ha/ano; nenhuma observação tem contexto completo (idade nula em PMC8247395, ano nulo em PMC10949791); não há matriz de marcadores local.
- O inventário (Sprint 6) passou a 5 pares comparáveis. Ele escrevia "elegível para baseline: sim" pelo critério antigo (≥ 1 par); a frase foi trocada por "Critério da Sprint 6: atendido" e uma nota de que a decisão vinculante é a do gate v2.

## Terceira rodada (2026-12-23, composição e cultivares comerciais)
Buscas no Europe PMC por RB867515, SP80-3280, R570, ROC22 e Q208 com termos de matéria seca. 5 textos coletados (`cc by`); 3 deles (PMC11013474, PMC6374332, PMC9110458) só baixaram na terceira tentativa, depois de dois tempos de leitura esgotados.

| DOI | PMCID | Cultivares com genótipo em tabela | Decisão |
|---|---|---|---|
| 10.1186/s13068-019-1588-3 | PMC6796448 | 6 (FIJI62, MQ239, Q124, Q208, SRA1, SRA5) | Não rascunhado: tabela transposta (ver abaixo) |
| 10.1186/s13068-020-01837-2 | PMC7724889 | 2 (KQ228, Q208) | Nada no escopo: composição só em figuras e em % do AIR, não da matéria seca |
| 10.3389/fpls.2019.00119 | PMC6374332 | 7 (KQ228, MQ239, Q124, Q138, Q208, Q232, SRA1) | Nada no escopo: Tabela 1 só tem perfilhos, folhas e raízes |
| 10.1007/s00122-022-04058-3 | PMC9110458 | 0 em tabela (16 citadas no texto) | Nada no escopo: sem tabela por cultivar com biomassa ou composição |
| 10.3390/plants13070937 | PMC11013474 | 0 em tabela | Nada no escopo: RB867515 e RB855536, produtividade só em figuras |

PMC6796448 tem o que o gate v2 procura em composição: Tabelas 1 (folha) e 2 (colmo) em % da matéria seca, Meringa (SRA), plantas de 12 meses colhidas em novembro de 2017, triplicata. Dois obstáculos:
- As cultivares estão no cabeçalho e as características nas linhas. O `check` exige cultivar e valor no mesmo trecho literal, e cada linha da tabela é uma linha do texto; nenhuma linha passa sem mudar a regra.
- Celulose: a tabela dá glucana; o texto diz "glucan (cellulose)" e "xylan (hemicellulose)". Registrar glucana como celulose seguiria o rótulo dos autores, mas é uma aproximação a decidir pelo responsável.

## Quarta rodada (2026-12-23, germoplasma, híbridos e seca)
6 buscas (GT42, coleções e híbridos com *S. spontaneum*/*Erianthus*, composição de variedades, CC 01-1940, energy cane). 5 textos coletados (`cc by`), nada rascunhado:

| DOI | PMCID | Cultivares com genótipo em tabela | Decisão |
|---|---|---|---|
| 10.1038/s41598-020-78329-8 | PMC7726553 | 1 (CO419, só como genitor) | Nada no escopo: biomassa seca por clone só na Figura 1; "Fibre %" sem base declarada; 28 clones indianos sem genótipo |
| 10.3390/plants14050796 | PMC11902036 | 1 (KK3) | Não rascunhado: uma cultivar com genótipo |
| 10.3389/fpls.2025.1649112 | PMC12678397 | 2 (NI9, NIF8) | Não rascunhado: duas cultivares com genótipo |
| 10.7717/peerj.20822 | PMC12925413 | 0 | Não rascunhado |
| 10.3390/plants15233697 | PMC13861926 | 1 (KK3) | Não rascunhado: uma cultivar com genótipo |

Leitura: depois de 4 rodadas e 24 artigos, só 2 deram linhas no escopo. Painéis grandes guardam os valores em material suplementar ou figuras, que o fluxo não lê.

## PMC6796448 liberado (2026-12-23, ADR-0020)
O responsável escolheu "Liberar PMC6796448". O `check` passou a aceitar `header_excerpt` em tabela transposta e a conferir a coluna por máquina (INV-61). Glucana continua fora: não é registrada como celulose.

Rascunho `var/curation/drafts/PMC6796448-fibra-colmo.jsonl`, `check` válido em 7/7:
- Tabela 2 (colmo, % da matéria seca do material não extraído), linha "Total fiber"; fibra total = glucana + xilana + AIL + ASL, segundo a nota da tabela.
- Valores (média; o desvio-padrão da célula não é gravado): FIJI_62 25.3, MQ239 30, Q124 21.9, Q208 27.3, QBN13-10020 40.5, SRA1 25.7, SRA5 35.1. Batem com a faixa do texto para o colmo (21.9 a 40.5%).
- Contexto: Meringa Station (SRA), plantas de 12 meses, colheita em novembro de 2017, 3 repetições biológicas (2 colmos da mesma planta cada). Ciclo e irrigação não escritos: nulos.
- Prova negativa nos dados reais: trocar a cultivar de duas linhas dá `coluna da cultivar não confere` nas duas.
- QBN13-10020 não tem genótipo no inventário; as outras 6 têm (FIJI62, MQ239, Q124, Q208, SRA1, SRA5).

Efeito esperado se confirmado: grupo `trait:fiber (%, dry)`, que não é alvo do gate v2 (os alvos são biomassa em t/ha/ano e celulose). O gate continua em "não treinar".

Revisão (2026-12-23): as 7 linhas foram confirmadas pelo responsável (revisor `BB`). Inventário com 87 observações verificadas; gate v2 em "não treinar".

Pontos para o revisor: a folha (Tabela 1) ficou de fora para não misturar tecidos no mesmo grupo; a média copiada é a de 3 repetições biológicas de uma planta cada.

## Quinta rodada (2026-12-23, composição com tabela transposta liberada)
6 buscas de composição da parede celular (lignina, celulose, NREL, SP80-3280, RB867515, energy cane). 6 textos coletados (`cc by`; 2 só na segunda tentativa), nada rascunhado:

| DOI | PMCID | Cultivares com genótipo em tabela | Decisão |
|---|---|---|---|
| 10.3390/molecules25030623 | PMC7037451 | 0 | Não rascunhado |
| 10.1038/s41598-019-42350-3 | PMC6458172 | 0 | Não rascunhado |
| 10.3389/fpls.2021.637166 | PMC7935522 | 0 em tabela (5 citadas) | Não rascunhado |
| 10.1007/s11103-016-0434-2 | PMC4837222 | 1 (RB867515) | Não rascunhado: uma cultivar com genótipo |
| 10.1371/journal.pone.0134964 | PMC4529190 | 1 (RB867515) | Não rascunhado: uma cultivar com genótipo |
| 10.1186/s12864-020-07091-y | PMC7526157 | 0 em tabela (6 citadas) | Não rascunhado |

Leitura: em 30 artigos lidos em 5 rodadas, 3 deram linhas no escopo (87 observações, 2 publicações de biomassa e 1 de fibra).

## Como revisar
Num terminal interativo, com um pseudônimo ou iniciais como revisor (fica gravado localmente):

```text
uv run --frozen --no-sync biogen curation review var/curation/drafts/PMC10949791-biomassa.jsonl --reviewer <ID>
uv run --frozen --no-sync biogen curation review var/curation/drafts/PMC10949791-fibra.jsonl --reviewer <ID>
uv run --frozen --no-sync biogen curation review var/curation/drafts/PMC6796448-fibra-colmo.jsonl --reviewer <ID>
```

Depois: `biogen baseline assess` e `biogen inventory report`.

## Glucana × celulose: decisão (2026-12-27)
O responsável decidiu manter a glucana fora: não é registrada como celulose nem como característica própria (ADR-0020). Nenhuma linha nova; inventário e gate v2 inalterados.
