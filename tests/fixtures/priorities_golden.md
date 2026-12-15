# Priorização de alvos de curadoria sob incerteza (Sprint 6)

Gerado por `biogen prioritize` a partir do relatório de inventário, sem rede. **Não é previsão de biomassa**: ordena as cultivares com genótipo (metadado ENA) pela chance de uma curadoria fenotípica gerar pares genótipo × fenótipo. Especificação: `docs/specs/hypotheses-uncertainty-review.md`.

## Método
Critérios normalizados em [0, 1]: genomic, expression, brazil, literature. Ativos (variam entre as candidatas): genomic, expression, brazil; inativos (constantes, fora da amostragem): literature. Pesos incertos: 41 amostras Dirichlet(1, 1, 1) sobre os critérios ativos, semente 20261215. Para cada cultivar: posto com pesos iguais, posto médio, intervalo 5–95% e P(top 10).

Correlação de Spearman entre os critérios genômico e de expressão: -0.649. Os dois medem esforço de sequenciamento; correlação alta significa que contam quase a mesma coisa duas vezes.

Candidatas: 5. Impressão digital das entradas (SHA-256): `eaaa0cbb6612e003e96ab23f9c43eaebe6cbbb41b52e1e043d483e88e8d8fa5e`.

Top 10 estável (P ≥ 0.9): SP1, A2, B3, C4, Ä5.

| Cultivar | Genômica | Expressão | Brasil | Literatura | Posto (pesos iguais) | Posto médio | Intervalo 5–95% | P(top 10) |
|---|---|---|---|---|---|---|---|---|
| SP1 | 0.63 | 0.61 | 1 | 0 | 1 | 1.34 | 1–3 | 1.000 |
| A2 | 1.00 | 0.39 | 0 | 0 | 2 | 2.17 | 1–3 | 1.000 |
| B3 | 1.00 | 0.00 | 0 | 0 | 3 | 3.39 | 2–4 | 1.000 |
| C4 | 0.00 | 1.00 | 0 | 0 | 4 | 3.41 | 1–5 | 1.000 |
| Ä5 | 0.63 | 0.00 | 0 | 0 | 5 | 4.68 | 4–5 | 1.000 |

## Ressalvas
- Pesos e critérios são escolhas de engenharia sem calibração empírica; o intervalo mostra a sensibilidade a elas, não a correção delas.
- Volume depositado reflete esforço de sequenciamento e interesse de grupos de pesquisa (viés de seleção), não mérito agronômico.
- Mesmo nome de cultivar não garante o mesmo material genético.
