# Inventário genômico e fenotípico — compatibilidade e lacunas

Gerado por `biogen inventory report` a partir do inventário local e do catálogo, sem rede. Fonte genômica: ENA/EMBL-EBI (metadados INSDC); cada linha é rastreável às accessions no JSON do relatório.

## 1. Instantâneo
Fonte: ENA Portal API (EMBL-EBI), tax_tree(4546). Quarentena: 0. Observações curadas: 1 (não verificadas: 0).

| Tipo | Registros | Coleta | SHA-256 do bruto |
|---|---|---|---|
| assembly | 1 | 2026-12-14T00:00:00+00:00 | `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa` |
| read_run | 7 | 2026-12-14T00:00:00+00:00 | `rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr` |
| sample | 6 | 2026-12-14T00:00:00+00:00 | `ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss` |

## 2. Qualidade do campo cultivar

| Tipo | Classe | Registros |
|---|---|---|
| assembly | named | 1 |
| read_run | named | 7 |
| sample | composite | 1 |
| sample | missing | 1 |
| sample | named | 4 |

Chaves com mais de uma grafia de origem (fundidas só por caixa, acento e pontuação): 1. Lista completa no JSON.

## 3. Matriz por cultivar
Cultivares nomeadas: 4. Tabela com as 40 de maior volume de dados; a matriz completa está no JSON.

| Cultivar | Grafias | Amostras | Corridas | Montagens | Genótipo | Expressão | Títulos | Observações |
|---|---|---|---|---|---|---|---|---|
| SP803280 | SP80-3280, SP803280 | 2 | RNA-Seq (TRANSCRIPTOMIC) 1, WGS (GENOMIC) 1 | 1 | sim | sim | 1 | 1 |
| Q240 | Q240 | 1 | AMPLICON (METAGENOMIC) 1, GBS (GENOMIC) 1 | 0 | sim | não | 0 | 0 |
| CP881762 | CP881762 | 0 | AMPLICON (GENOMIC) 1, RNA-Seq (METATRANSCRIPTOMIC) 1 | 0 | não | não | 0 | 0 |
| RB867515 | RB867515 | 1 | RNA-Seq (TRANSCRIPTOMIC) 1 | 0 | não | sim | 1 | 0 |

## 4. Compatibilidade
Genótipo = montagem ou corrida de genoma amplo (WGS, WXS, GBS, RAD-Seq) com origem GENOMIC; AMPLICON (sequenciamento dirigido, não genoma amplo) não conta. Expressão = RNA-Seq ou miRNA-Seq com origem TRANSCRIPTOMIC. Par comparável = genótipo e observação curada verificada da mesma característica, unidade e base (seca e fresca separadas).

| Indicador | Cultivares |
|---|---|
| named_cultivars | 4 |
| with_genotype | 2 |
| with_expression | 2 |
| with_literature | 2 |
| with_observations | 1 |
| with_comparable_pairs | 1 |

Títulos do catálogo que citam um código de cultivar: 2.
- RB867515: Biomass of RB 86-7515 under drought (pub:openalex:W3; trait:biomass)
- SP803280: Fiber and lignin of SP80-3280 in Brazil (pub:doi:10.1/a; trait:fiber, trait:lignin)

## 5. Lacunas
- Cultivares com genótipo e sem nenhuma observação fenotípica: 1.
- Características do léxico sem observação: trait:biomass, trait:cane-yield, trait:cellulose, trait:hemicellulose, trait:lignin, trait:sucrose.
- Registros sem cultivar identificada: sample 2.
- Prefixo RB (Brasil): 1 — RB867515.
- Prefixo SP (Brasil): 1 — SP803280.
- Prefixo IAC (Brasil): 0 — nenhuma.
- Prefixo CTC (Brasil): 0 — nenhuma.

## 6. Decisão para o baseline
Pares comparáveis: **1**. Critério da Sprint 6 (≥ 1 par): **atendido** — há pares comparáveis, mas isso não autoriza treino: o critério de ≥ 1 par é da Sprint 6 e foi substituído pelo gate v2 (hoje v4).

Decisão vinculante de treino: gate v4 (`biogen baseline assess`, docs/reports/baseline-decision-v4.md, docs/specs/baseline-gate-v4.md). Este inventário não autoriza treino.

## Ressalvas
- Cana comercial é híbrida e poliploide/aneuploide: genótipo diploide não pode ser inferido.
- Mesmo nome de cultivar não garante o mesmo material genético (acessos, clones, erros de submissão).
- Menção em título não é medição; só observações curadas com trecho verificado contam.
- Fonte genômica: ENA/EMBL-EBI (metadados INSDC); cobertura não auditada contra o NCBI.
