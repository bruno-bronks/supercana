# Decisão de baseline preditivo (protocolo v2)

Gerado por `biogen baseline assess` a partir do inventário e do relatório da Sprint 4, sem rede e sem treino. Protocolo pré-registrado em `docs/specs/baseline-gate.md`.

## 1. Decisão
**não treinar** (treinar: não).

- trait:biomass (t/ha/yr, dry): 1/30 cultivares com genótipo e fenótipo; 1/3 publicações; 0/2 dobras; 1/30 com marcadores; 0/30 com contexto de ensaio
- trait:cellulose (%, dry): 0/30 cultivares com genótipo e fenótipo; 0/3 publicações; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- nenhuma observação com contexto de ensaio completo (ciclo, idade, irrigação, local, ano, repetições, ensaio): campo não informado na fonte fica nulo e a observação não conta

Impressão digital das entradas (SHA-256): `7400dbb8814fe7ca95a5d78ee00350fdd2c25016c5427af4cb407add653e4920`.

## 2. Entradas
Cultivares nomeadas: 3. Com genótipo (metadado): 3. Observações verificadas: 2 (excluídas por trecho não verificado: 1). Cultivares com matriz de marcadores: 1.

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
| trait:biomass (t/ha/yr, dry) | sim | 1 | 1 | 1 | 0 | 1 | 0 | não |
| trait:cellulose (%, dry) | sim | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:lignin (%, dry) | não | 1 | 1 | 1 | 0 | 0 | 0 | não |

## 5. Prioridades de curadoria fenotípica
Cultivares com genótipo (metadado ENA) e sem observação verificada, por volume de evidência genômica (montagens + corridas WGS/WXS/GBS/RAD-Seq GENOMIC).

| Cultivar | Evidência genômica | Brasil | Títulos no catálogo |
|---|---|---|---|
| RB867515 | 3 | sim | 1 |
