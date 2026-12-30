# Decisão de baseline preditivo (protocolo v4)

Gerado por `biogen baseline assess` a partir do inventário e do relatório da Sprint 4, sem rede e sem treino. Protocolo pré-registrado em `docs/specs/baseline-gate.md` (v1 a v3) e `docs/specs/baseline-gate-v4.md`.

## 1. Decisão
**não treinar** (treinar: não).

- trait:biomass (t/ha/yr, dry, aboveground, plot-harvest): 1/30 cultivares com genótipo e fenótipo; 1/3 fontes independentes; 0/2 dobras; 1/30 com marcadores; 0/30 com contexto de ensaio
- trait:biomass (t/ha/yr, dry, aboveground, component-sum): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:cellulose (%, dry, stalk, two-stage-acid): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:cellulose (%, dry, stalk, detergent): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:cellulose (%, dry, stalk, nir-prediction): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:cane-yield (t/ha, fresh, stalk, plot-weighing): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:fiber (%, fresh, stalk, press-method): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:fiber (%, fresh, stalk, direct-wash): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:fiber (%, fresh, stalk, nir-prediction): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:fiber (%, dry, stalk, two-stage-acid): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:fiber (%, dry, stalk, detergent): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- trait:fiber (%, dry, stalk, nir-prediction): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio
- nenhuma observação com contexto de ensaio completo (ciclo, idade, irrigação, local, ano, repetições, ensaio): campo não informado na fonte fica nulo e a observação não conta

Impressão digital das entradas (SHA-256): `5c23cfb5c3f068f4f43a75991eff6a0c590bce28d74bc48dcbfcf040ccf7bf51`.

## 2. Entradas
Cultivares nomeadas: 3. Com genótipo (metadado): 3. Observações verificadas: 2 (excluídas por trecho não verificado: 1). Cultivares com matriz de marcadores: 1.

## 3. Protocolo (versão 4)
- Mínimo de cultivares com genótipo e fenótipo no grupo: 30.
- Grupo: trait, unit, basis, tissue, method_class; classes que nunca passam: model-estimate, other, unclassified.
- Alvos: 5 de energia e 7 substitutos; só grupo-alvo decide; nível registrado = energia se algum alvo de energia passa, senão substituto; baseline substituto nunca é apresentado como preditor de biomassa seca ou celulose.
- Elegibilidade: elegível = cultivar com genótipo no relatório ENA ou com linha na matriz de marcadores.
- Mínimo de fontes independentes: 3 (fonte = publicações ligadas por um mesmo ensaio (local, ano e identificador, todos informados e normalizados); sem os três campos, a publicação é a fonte).
- Dobras: fontes com ≥ 10 cultivares elegíveis exclusivas; mínimo 2.
- Validação: leave-one-source-out agrupado por fonte e cultivar (fonte = publicações do mesmo ensaio): cultivares da fonte de teste saem do treino; comparador: média do treino; métricas: RMSE, Spearman.
- Unidade de análise: cultivar × publicação × ambiente; média dentro da publicação, ponderada pelo n informado.
- Contexto obrigatório: cycle, age_months, irrigation, site, year, replicates, trial.
- Regra de vitória: RMSE menor que o da média do treino em ≥ 2/3 das dobras e Spearman agrupado com IC 95% por bootstrap acima de 0; reportar também o RMSE após centralizar pela média da publicação de teste (limites de engenharia, sem calibração).
- Limites provisórios (decisão de engenharia, sujeitos à revisão científica).

## 4. Grupos (característica, unidade, base, tecido, classe de método)

| Grupo | Nível | Com fenótipo | Elegíveis | Publicações | Fontes | Dobras | Marcadores | Contexto | Passa |
|---|---|---|---|---|---|---|---|---|---|
| trait:biomass (t/ha/yr, dry, aboveground, plot-harvest) | energia | 1 | 1 | 1 | 1 | 0 | 1 | 0 | não |
| trait:biomass (t/ha/yr, dry, aboveground, component-sum) | energia | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:cellulose (%, dry, stalk, two-stage-acid) | energia | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:cellulose (%, dry, stalk, detergent) | energia | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:cellulose (%, dry, stalk, nir-prediction) | energia | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:cane-yield (t/ha, fresh, stalk, plot-weighing) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, fresh, stalk, press-method) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, fresh, stalk, direct-wash) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, fresh, stalk, nir-prediction) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, dry, stalk, two-stage-acid) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, dry, stalk, detergent) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, dry, stalk, nir-prediction) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:lignin (%, dry, stalk, two-stage-acid) | — | 1 | 1 | 1 | 1 | 0 | 0 | 0 | não |

## 5. Prioridades de curadoria fenotípica
Cultivares com genótipo (metadado ENA) e sem observação verificada, por volume de evidência genômica (montagens + corridas WGS/WXS/GBS/RAD-Seq GENOMIC).

| Cultivar | Evidência genômica | Brasil | Títulos no catálogo |
|---|---|---|---|
| RB867515 | 3 | sim | 1 |
