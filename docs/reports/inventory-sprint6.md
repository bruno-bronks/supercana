# Inventário genômico e fenotípico — compatibilidade e lacunas

Gerado por `biogen inventory report` a partir do inventário local e do catálogo, sem rede. Fonte genômica: ENA/EMBL-EBI (metadados INSDC); cada linha é rastreável às accessions no JSON do relatório.

## 1. Instantâneo
Fonte: ENA Portal API (EMBL-EBI), tax_tree(4546). Quarentena: 0. Observações curadas: 80 (não verificadas: 0).

| Tipo | Registros | Coleta | SHA-256 do bruto |
|---|---|---|---|
| assembly | 39 | 2026-12-15T16:33:42.975274+00:00 | `4e91e7d2a8ef1651f05c2e753b5b2d82bad0f979a0e2775b5350616ba6037afe` |
| read_run | 8623 | 2026-12-15T16:33:40.396921+00:00 | `0c322395d68c899fac6a0d6301650a1b7463cf65e5f870cf70be6486fc12f4a6` |
| sample | 8308 | 2026-12-15T16:33:37.946079+00:00 | `bbb2d23d581de717f19ee03c88497f22d2fb66d1a6f3c605cd6737f52b4cd297` |
| study | 831 | 2026-12-15T16:33:37.030622+00:00 | `a626309bcc385cc0ab126f0f8986556ebdce8cdc6ffefecdc13d3b279d7ea06b` |
| taxon | 151 | 2026-12-15T16:33:35.873301+00:00 | `dbded08ad5bc7ff74be83c28cdf24c2ef05bad24bc5b975513fb123930c0727b` |

## 2. Qualidade do campo cultivar

| Tipo | Classe | Registros |
|---|---|---|
| assembly | missing | 19 |
| assembly | named | 19 |
| assembly | unresolved | 1 |
| read_run | composite | 180 |
| read_run | missing | 3392 |
| read_run | named | 4776 |
| read_run | species | 201 |
| read_run | unresolved | 74 |
| sample | composite | 169 |
| sample | missing | 3401 |
| sample | named | 4459 |
| sample | species | 181 |
| sample | unresolved | 98 |

Chaves com mais de uma grafia de origem (fundidas só por caixa, acento e pontuação): 106. Lista completa no JSON.

## 3. Matriz por cultivar
Cultivares nomeadas: 1337. Tabela com as 40 de maior volume de dados; a matriz completa está no JSON.

| Cultivar | Grafias | Amostras | Corridas | Montagens | Genótipo | Expressão | Títulos | Observações |
|---|---|---|---|---|---|---|---|---|
| SP803280 | SP80-3280, SP803280 | 284 | AMPLICON (METAGENOMIC) 120, POOLCLONE (GENOMIC) 10, RNA-Seq (TRANSCRIPTOMIC) 175, Synthetic-Long-Read (GENOMIC) 1, Synthetic-Long-Read (OTHER) 1, WGS (GENOMIC) 35 | 3 | sim | sim | 0 | 0 |
| LAPURPLE | LA Purple, LA-purple | 81 | ATAC-seq (GENOMIC) 2, RNA-Seq (TRANSCRIPTOMIC) 189, WGS (GENOMIC) 108 | 1 | sim | sim | 0 | 0 |
| SES208 | SES 208, SES-208, SES208, Ses 208 | 171 | AMPLICON (GENOMIC) 2, ATAC-seq (GENOMIC) 2, Bisulfite-Seq (GENOMIC) 4, OTHER (TRANSCRIPTOMIC) 1, RNA-Seq (TRANSCRIPTOMIC) 147, miRNA-Seq (TRANSCRIPTOMIC) 12, ncRNA-Seq (TRANSCRIPTOMIC) 1 | 0 | não | sim | 1 | 0 |
| R570 | R 570, R570 | 121 | AMPLICON (GENOMIC) 2, MRE-Seq (GENOMIC) 1, OTHER (GENOMIC) 94, OTHER (TRANSCRIPTOMIC) 29, RNA-Seq (TRANSCRIPTOMIC) 38, WGS (GENOMIC) 48 | 1 | sim | sim | 0 | 0 |
| Q240 | Q240 | 151 | RNA-Seq (TRANSCRIPTOMIC) 150, WGS (GENOMIC) 1 | 0 | sim | sim | 0 | 2 |
| CP881762 | CP88-1762, Cp 88-1762 | 143 | AMPLICON (GENOMIC) 112, MRE-Seq (GENOMIC) 1, RNA-Seq (TRANSCRIPTOMIC) 30 | 0 | não | sim | 0 | 0 |
| ROC22 | ROC22, sugarcane cultivar ROC22 | 117 | OTHER (GENOMIC) 2, RNA-Seq (METATRANSCRIPTOMIC) 12, RNA-Seq (TRANSCRIPTOMIC) 69, WGS (GENOMIC) 4, miRNA-Seq (TRANSCRIPTOMIC) 13 | 0 | sim | sim | 0 | 0 |
| GT42 | GT42 | 97 | RNA-Seq (TRANSCRIPTOMIC) 95, WGS (GENOMIC) 6 | 0 | sim | sim | 0 | 0 |
| KQ228 | KQ228 | 78 | RNA-Seq (TRANSCRIPTOMIC) 76, WGS (GENOMIC) 6 | 0 | sim | sim | 0 | 2 |
| XINTAITANG22 | Xintaitang 22 | 78 | RNA-Seq (TRANSCRIPTOMIC) 78 | 0 | não | sim | 0 | 0 |
| BADILA | BADILA, Badila | 77 | AMPLICON (GENOMIC) 1, OTHER (GENOMIC) 1, RNA-Seq (TRANSCRIPTOMIC) 54, miRNA-Seq (TRANSCRIPTOMIC) 15 | 0 | não | sim | 0 | 0 |
| SP701143 | SP 70-1143, SP70-1143 | 46 | AMPLICON (GENOMIC) 1, MRE-Seq (GENOMIC) 3, OTHER (TRANSCRIPTOMIC) 1, RNA-Seq (TRANSCRIPTOMIC) 37, WGS (GENOMIC) 1, ncRNA-Seq (TRANSCRIPTOMIC) 1 | 1 | sim | sim | 0 | 0 |
| GXS8716 | GXS87-16 | 13 | FL-cDNA (TRANSCRIPTOMIC) 4, RNA-Seq (TRANSCRIPTOMIC) 9, WGS (GENOMIC) 61 | 1 | sim | sim | 0 | 0 |
| ZHONGZHENO2 | Zhongzhe No.2 | 42 | RNA-Seq (TRANSCRIPTOMIC) 42 | 0 | não | sim | 0 | 0 |
| ZHONGZHENO9 | Zhongzhe No.9 | 42 | RNA-Seq (TRANSCRIPTOMIC) 42 | 0 | não | sim | 0 | 0 |
| F36819 | F36-819 | 39 | AMPLICON (GENOMIC) 2, RNA-Seq (TRANSCRIPTOMIC) 37 | 0 | não | sim | 0 | 0 |
| NARENGA | Narenga, narenga | 37 | RNA-Seq (TRANSCRIPTOMIC) 36, WGS (GENOMIC) 1 | 0 | sim | sim | 0 | 0 |
| ROC16 | ROC16 | 37 | RNA-Seq (TRANSCRIPTOMIC) 37 | 0 | não | sim | 0 | 0 |
| Q200 | Q200 | 36 | RNA-Seq (TRANSCRIPTOMIC) 36 | 0 | não | sim | 0 | 0 |
| Q208 | Q208 | 32 | RNA-Seq (TRANSCRIPTOMIC) 31, WGS (GENOMIC) 1 | 0 | sim | sim | 0 | 2 |
| RB855453 | RB855453 | 56 | miRNA-Seq (TRANSCRIPTOMIC) 6 | 0 | não | sim | 0 | 0 |
| FUGUO1 | Fuguo 1 | 30 | RNA-Seq (TRANSCRIPTOMIC) 15, miRNA-Seq (TRANSCRIPTOMIC) 15 | 0 | não | sim | 0 | 0 |
| GT1180 | GT11-80 | 30 | RNA-Seq (TRANSCRIPTOMIC) 30 | 0 | não | sim | 0 | 0 |
| GT29 | GT29 | 30 | RNA-Seq (TRANSCRIPTOMIC) 30 | 0 | não | sim | 0 | 0 |
| ZZ9 | ZZ9 | 30 | RNA-Seq (TRANSCRIPTOMIC) 30 | 0 | não | sim | 0 | 0 |
| LCP85384 | LCP 85-384, LCP85-384, cultivar LCP 85-384 | 27 | RNA-Seq (TRANSCRIPTOMIC) 25, WGS (GENOMIC) 1 | 0 | sim | sim | 0 | 0 |
| NIF8 | NiF8 | 25 | RNA-Seq (TRANSCRIPTOMIC) 24, WGS (GENOMIC) 1 | 0 | sim | sim | 0 | 0 |
| GT21 | GT21 | 24 | RNA-Seq (TRANSCRIPTOMIC) 24 | 0 | não | sim | 0 | 0 |
| RB937570 | RB937570 | 24 | RNA-Seq (TRANSCRIPTOMIC) 24 | 0 | não | sim | 0 | 0 |
| RB975375 | RB975375 | 24 | RNA-Seq (TRANSCRIPTOMIC) 24 | 0 | não | sim | 0 | 0 |
| Q117 | Q117 | 34 | RNA-Seq (TRANSCRIPTOMIC) 9 | 0 | não | sim | 0 | 0 |
| YT55 | YT55 | 20 | RNA-Seq (TRANSCRIPTOMIC) 1, Synthetic-Long-Read (TRANSCRIPTOMIC) 1, miRNA-Seq (TRANSCRIPTOMIC) 18 | 0 | não | sim | 0 | 0 |
| GXB9 | GXB-9 | 18 | miRNA-Seq (TRANSCRIPTOMIC) 18 | 0 | não | sim | 0 | 0 |
| CO86032 | Co 86032, Co86032 | 19 | RNA-Seq (TRANSCRIPTOMIC) 13 | 0 | não | sim | 0 | 0 |
| MEX69290 | MEX 69-290 | 16 | RNA-Seq (TRANSCRIPTOMIC) 16 | 0 | não | sim | 0 | 0 |
| KK3 | KK3 | 13 | RNA-Seq (TRANSCRIPTOMIC) 12, WGS (GENOMIC) 3 | 1 | sim | sim | 0 | 0 |
| GT28 | GT28 | 14 | RNA-Seq (TRANSCRIPTOMIC) 14 | 0 | não | sim | 0 | 0 |
| GT44 | GT44 | 13 | RNA-Seq (TRANSCRIPTOMIC) 12, WGS (GENOMIC) 3 | 0 | sim | sim | 0 | 0 |
| HO069002 | Ho06-9002 | 13 | RNA-Seq (TRANSCRIPTOMIC) 12, WGS (GENOMIC) 3 | 0 | sim | sim | 0 | 0 |
| SP832847 | SP83-2847 | 14 | RNA-Seq (TRANSCRIPTOMIC) 14 | 0 | não | sim | 0 | 0 |

## 4. Compatibilidade
Genótipo = montagem ou corrida de genoma amplo (WGS, WXS, GBS, RAD-Seq) com origem GENOMIC; AMPLICON (sequenciamento dirigido, não genoma amplo) não conta. Expressão = RNA-Seq ou miRNA-Seq com origem TRANSCRIPTOMIC. Par comparável = genótipo e observação curada verificada da mesma característica, unidade e base (seca e fresca separadas).

| Indicador | Cultivares |
|---|---|
| named_cultivars | 1337 |
| with_genotype | 338 |
| with_expression | 283 |
| with_literature | 2 |
| with_observations | 7 |
| with_comparable_pairs | 5 |

Títulos do catálogo que citam um código de cultivar: 2.
- SES208: A genetic linkage map of Saccharum spontaneum L. 'SES 208'. (pub:doi:10.1093/genetics/134.4.1249; —)
- YT93159: YT93-159: A High-Yield and Early-Maturing Sugarcane Variety with Superior Agronomic Traits (pub:doi:10.3390/plants15213464; —)

## 5. Lacunas
- Cultivares com genótipo e sem nenhuma observação fenotípica: 333.
- Características do léxico sem observação: trait:cellulose, trait:fiber, trait:hemicellulose, trait:lignin, trait:sucrose.
- Registros sem cultivar identificada: assembly 20, read_run 3847, sample 3849.
- Prefixo RB (Brasil): 9 — RB72454, RB855453, RB867515, RB8677515, RB925345, RB937570, RB966928, RB966982, RB975375.
- Prefixo SP (Brasil): 8 — SP701143, SP701144, SP701145, SP701146, SP784467, SP803280, SP832847, SP903414.
- Prefixo IAC (Brasil): 5 — IACSP3046, IACSP933046, IACSP942094, IACSP967569, IACSP977065.
- Prefixo CTC (Brasil): 3 — CTC2, CTC6, CTC9001.

## 6. Decisão para o baseline
Pares comparáveis: **5**. Critério da Sprint 6 (≥ 1 par): **atendido** — há pares comparáveis, mas isso não autoriza treino: o critério de ≥ 1 par é da Sprint 6 e foi substituído pelo gate v2.

Decisão vinculante de treino: gate v2 (`biogen baseline assess`, docs/reports/baseline-decision-v2.md, docs/specs/baseline-gate.md). Este inventário não autoriza treino.

## Ressalvas
- Cana comercial é híbrida e poliploide/aneuploide: genótipo diploide não pode ser inferido.
- Mesmo nome de cultivar não garante o mesmo material genético (acessos, clones, erros de submissão).
- Menção em título não é medição; só observações curadas com trecho verificado contam.
- Fonte genômica: ENA/EMBL-EBI (metadados INSDC); cobertura não auditada contra o NCBI.
