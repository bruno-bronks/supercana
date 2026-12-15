# Decisão de baseline preditivo (protocolo v2)

Gerado por `biogen baseline assess` a partir do inventário e do relatório da Sprint 4, sem rede e sem treino. Protocolo pré-registrado em `docs/specs/baseline-gate.md`.

## 1. Decisão
**não treinar** (treinar: não).

- trait:biomass (t/ha/yr, dry): 0/30 cultivares com genótipo e fenótipo; 0/3 publicações; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:cellulose (%, dry): 0/30 cultivares com genótipo e fenótipo; 0/3 publicações; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- nenhuma matriz de marcadores local: metadado ENA indica sequência disponível, não genótipo chamado
- nenhuma observação com contexto de ensaio (ciclo, idade, irrigação, local, ano, repetições, ensaio): o esquema atual de observação não tem esses campos

Impressão digital das entradas (SHA-256): `80afa82f7986b0b3920db6679f7b022a2cddca6653bec4369e141aef997b9a5f`.

## 2. Entradas
Cultivares nomeadas: 1337. Com genótipo (metadado): 338. Observações verificadas: 0 (excluídas por trecho não verificado: 0). Cultivares com matriz de marcadores: 0.

## 3. Protocolo (versão 2)
- Mínimo de cultivares com genótipo e fenótipo no grupo: 30.
- Mínimo de publicações distintas: 3.
- Dobras: publicações com ≥ 10 cultivares elegíveis exclusivas; mínimo 2.
- Validação: leave-one-publication-out agrupado por publicação e cultivar: cultivares da publicação de teste saem do treino; comparador: média do treino; métricas: RMSE, Spearman.
- Unidade de análise: cultivar × publicação × ambiente; média dentro da publicação, ponderada pelo n informado.
- Contexto obrigatório: cycle, age_months, irrigation, site, year, replicates, trial.
- Regra de vitória: RMSE menor que o da média do treino em ≥ 2/3 das dobras e Spearman agrupado com IC 95% por bootstrap acima de 0; reportar também o RMSE após centralizar pela média da publicação de teste (limites de engenharia, sem calibração).
- Limites provisórios (decisão de engenharia, sujeitos à revisão científica).

## 4. Grupos (característica, unidade, base)

| Grupo | Primário | Com fenótipo | Elegíveis | Publicações | Dobras | Marcadores | Contexto | Passa |
|---|---|---|---|---|---|---|---|---|
| trait:biomass (t/ha/yr, dry) | sim | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:cellulose (%, dry) | sim | 0 | 0 | 0 | 0 | 0 | 0 | não |

## 5. Prioridades de curadoria fenotípica
Cultivares com genótipo (metadado ENA) e sem observação verificada, por volume de evidência genômica (montagens + corridas WGS/WXS/GBS/RAD-Seq GENOMIC).

| Cultivar | Evidência genômica | Brasil | Títulos no catálogo |
|---|---|---|---|
| LAPURPLE | 109 | não | 0 |
| GXS8716 | 62 | não | 0 |
| R570 | 49 | não | 0 |
| SP803280 | 38 | sim | 0 |
| GT42 | 6 | não | 0 |
| KQ228 | 6 | não | 0 |
| SRA5 | 5 | não | 0 |
| KK3 | 4 | não | 0 |
| ROC22 | 4 | não | 0 |
| AGOULE | 3 | não | 0 |
| B072106 | 3 | não | 0 |
| B74132 | 3 | não | 0 |
| CC011940 | 3 | não | 0 |
| CC05446 | 3 | não | 0 |
| CC06161 | 3 | não | 0 |
| CO285 | 3 | não | 0 |
| CP961252 | 3 | não | 0 |
| GLAGHA1286 | 3 | não | 0 |
| GT11 | 3 | não | 0 |
| GT44 | 3 | não | 0 |
| HO069002 | 3 | não | 0 |
| IM76238 | 3 | não | 0 |
| KACAI | 3 | não | 0 |
| KATHA8232 | 3 | não | 0 |
| KEWALI | 3 | não | 0 |
