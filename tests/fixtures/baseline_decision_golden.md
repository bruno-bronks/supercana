# Decisão de baseline preditivo (protocolo v5)

Gerado por `biogen baseline assess` a partir do inventário e do relatório da Sprint 4, sem rede e sem treino. Protocolo pré-registrado em `docs/specs/baseline-gate.md` (v1 a v3), `docs/specs/baseline-gate-v4.md` e `docs/specs/marker-panel.md` (v5).

## 1. Decisão
**não treinar** (treinar: não).

- trait:biomass (t/ha/yr, dry, aboveground, plot-harvest): 1/30 cultivares com genótipo e fenótipo; 1/3 fontes independentes; 0/2 dobras; 1/30 com marcadores; 0/30 com contexto de ensaio; painel: aprovado
- trait:biomass (t/ha/yr, dry, aboveground, component-sum): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:cellulose (%, dry, stalk, two-stage-acid): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:cellulose (%, dry, stalk, detergent): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:cellulose (%, dry, stalk, nir-prediction): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:cane-yield (t/ha, fresh, stalk, plot-weighing): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:fiber (%, fresh, stalk, press-method): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:fiber (%, fresh, stalk, direct-wash): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:fiber (%, fresh, stalk, nir-prediction): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:fiber (%, dry, stalk, two-stage-acid): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:fiber (%, dry, stalk, detergent): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- trait:fiber (%, dry, stalk, nir-prediction): 0/30 cultivares com genótipo e fenótipo; 0/3 fontes independentes; 0/2 dobras; 0/30 com marcadores; 0/30 com contexto de ensaio; painel: nenhum painel ligado
- nenhuma observação com contexto de ensaio completo (ciclo, idade, irrigação, local, ano, repetições, ensaio): campo não informado na fonte fica nulo e a observação não conta

Impressão digital das entradas (SHA-256): `9ac67230358d61f609ff5dd000711cd44d1577b243fba017775dfa2bc9a99112`.

## 2. Entradas
Cultivares nomeadas: 3. Com genótipo (metadado): 3. Observações verificadas: 2 (excluídas por trecho não verificado: 1). Cultivares em painéis de marcadores: 1. Painéis: 1. Vínculos de identidade por evidência: 2.

## 3. Protocolo (versão 5)
- Mínimo de cultivares com genótipo e fenótipo no grupo: 30.
- Grupo: trait, unit, basis, tissue, method_class; classes que nunca passam: model-estimate, other, unclassified.
- Alvos: 5 de energia e 7 substitutos; só grupo-alvo decide; nível registrado = energia se algum alvo de energia passa, senão substituto; baseline substituto nunca é apresentado como preditor de biomassa seca ou celulose.
- Elegibilidade: elegível = cultivar com genótipo no relatório ENA ou com vínculo de identidade a um painel de marcadores importado.
- Identidade: marcada = cultivar do grupo cuja observação verificada tem vínculo de identidade: mesmo conjunto do painel e mesma chave, ou vínculo por evidência literal com revisor humano; nome igual sozinho nunca basta.
- Painel: painéis ligados às cultivares marcadas do grupo: mesma referência (nome e versão) e ≥ 1000 marcadores comuns a todos (cromossomo, posição, ref e alt; sem liftover nem reorientação de alelos).
- Mínimo de fontes independentes: 3 (fonte = publicações ligadas por um mesmo ensaio (local, ano e identificador, todos informados e normalizados); sem os três campos, a publicação é a fonte).
- Dobras: fontes com ≥ 10 cultivares elegíveis exclusivas; mínimo 2.
- Validação: leave-one-source-out agrupado por fonte e cultivar (fonte = publicações do mesmo ensaio): cultivares da fonte de teste saem do treino; comparador: média do treino; métricas: RMSE, Spearman.
- Unidade de análise: cultivar × publicação × ambiente; média dentro da publicação, ponderada pelo n informado.
- Contexto obrigatório: cycle, age_months, irrigation, site, year, replicates, trial.
- Regra de vitória: RMSE menor que o da média do treino em ≥ 2/3 das dobras e Spearman agrupado com IC 95% por bootstrap acima de 0; reportar também o RMSE após centralizar pela média da publicação de teste (limites de engenharia, sem calibração).
- Limites provisórios (decisão de engenharia, sujeitos à revisão científica).

## 4. Grupos (característica, unidade, base, tecido, classe de método)

| Grupo | Nível | Com fenótipo | Elegíveis | Publicações | Fontes | Dobras | Marcadores | Painéis | Marcadores comuns | Contexto | Passa |
|---|---|---|---|---|---|---|---|---|---|---|---|
| trait:biomass (t/ha/yr, dry, aboveground, plot-harvest) | energia | 1 | 1 | 1 | 1 | 0 | 1 | 1 | 1000 | 0 | não |
| trait:biomass (t/ha/yr, dry, aboveground, component-sum) | energia | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:cellulose (%, dry, stalk, two-stage-acid) | energia | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:cellulose (%, dry, stalk, detergent) | energia | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:cellulose (%, dry, stalk, nir-prediction) | energia | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:cane-yield (t/ha, fresh, stalk, plot-weighing) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, fresh, stalk, press-method) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, fresh, stalk, direct-wash) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, fresh, stalk, nir-prediction) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, dry, stalk, two-stage-acid) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, dry, stalk, detergent) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:fiber (%, dry, stalk, nir-prediction) | substituto | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | não |
| trait:lignin (%, dry, stalk, two-stage-acid) | — | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | não |

## 5. Prioridades de curadoria fenotípica
Cultivares com genótipo (metadado ENA) e sem observação verificada, por volume de evidência genômica (montagens + corridas WGS/WXS/GBS/RAD-Seq GENOMIC).

| Cultivar | Evidência genômica | Brasil | Títulos no catálogo |
|---|---|---|---|
| RB867515 | 3 | sim | 1 |
