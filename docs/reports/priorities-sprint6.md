# Priorização de alvos de curadoria sob incerteza (Sprint 6)

Gerado por `biogen prioritize` a partir do relatório de inventário, sem rede. **Não é previsão de biomassa**: ordena as cultivares com genótipo (metadado ENA) pela chance de uma curadoria fenotípica gerar pares genótipo × fenótipo. Especificação: `docs/specs/hypotheses-uncertainty-review.md`.

## Método
Critérios normalizados em [0, 1]: genomic, expression, brazil, literature. Ativos (variam entre as candidatas): genomic, expression, brazil; inativos (constantes, fora da amostragem): literature. Pesos incertos: 2000 amostras Dirichlet(1, 1, 1) sobre os critérios ativos, semente 20261215. Para cada cultivar: posto com pesos iguais, posto médio, intervalo 5–95% e P(top 10).

Correlação de Spearman entre os critérios genômico e de expressão: 0.242. Os dois medem esforço de sequenciamento; correlação alta significa que contam quase a mesma coisa duas vezes.

Candidatas: 338. Impressão digital das entradas (SHA-256): `8dd8de202cd0219028f0eb0a3ad2ff15379df2db9600e1de67763397f967585f`.

Top 10 estável (P ≥ 0.9): SP803280, LAPURPLE, R570, GT42, KQ228, SP701143, ROC22.

| Cultivar | Genômica | Expressão | Brasil | Literatura | Posto (pesos iguais) | Posto médio | Intervalo 5–95% | P(top 10) |
|---|---|---|---|---|---|---|---|---|
| SP803280 | 0.78 | 0.99 | 1 | 0 | 1 | 1.21 | 1–2 | 1.000 |
| LAPURPLE | 1.00 | 1.00 | 0 | 0 | 2 | 2.87 | 1–5 | 1.000 |
| R570 | 0.83 | 0.70 | 0 | 0 | 5 | 5.66 | 3–10 | 1.000 |
| GT42 | 0.41 | 0.87 | 0 | 0 | 7 | 6.20 | 4–8 | 1.000 |
| KQ228 | 0.41 | 0.83 | 0 | 0 | 8 | 7.56 | 6–9 | 1.000 |
| SP701143 | 0.23 | 0.69 | 1 | 0 | 3 | 4.32 | 2–9 | 0.987 |
| ROC22 | 0.34 | 0.84 | 0 | 0 | 9 | 8.44 | 6–10 | 0.955 |
| RB867515 | 0.15 | 0.40 | 1 | 0 | 4 | 11.10 | 3–25 | 0.728 |
| GXS8716 | 0.88 | 0.44 | 0 | 0 | 6 | 8.85 | 3–22 | 0.673 |
| Q240 | 0.15 | 0.96 | 0 | 0 | 11 | 21.96 | 3–136 | 0.562 |
| RB72454 | 0.15 | 0.00 | 1 | 0 | 10 | 24.20 | 4–144 | 0.514 |
| NARENGA | 0.15 | 0.69 | 0 | 0 | 12 | 30.27 | 9–137 | 0.215 |
| KK3 | 0.34 | 0.49 | 0 | 0 | 13 | 12.80 | 9–16 | 0.148 |
| SRA5 | 0.38 | 0.26 | 0 | 0 | 24 | 20.11 | 9–26 | 0.122 |
| Q208 | 0.15 | 0.66 | 0 | 0 | 14 | 31.98 | 10–138 | 0.081 |
| GT44 | 0.29 | 0.49 | 0 | 0 | 15 | 14.36 | 11–17 | 0.013 |
| HO069002 | 0.29 | 0.49 | 0 | 0 | 16 | 15.36 | 12–18 | 0.000 |
| GT11 | 0.29 | 0.47 | 0 | 0 | 17 | 17.16 | 13–22 | 0.000 |
| LC05136 | 0.29 | 0.44 | 0 | 0 | 20 | 19.27 | 14–24 | 0.000 |
| YZ081609 | 0.29 | 0.44 | 0 | 0 | 21 | 20.27 | 15–25 | 0.000 |
| OIDENG | 0.23 | 0.49 | 0 | 0 | 22 | 22.91 | 17–50 | 0.000 |
| YELLOWCALEDONIA | 0.23 | 0.49 | 0 | 0 | 23 | 23.91 | 18–51 | 0.000 |
| Q138 | 0.29 | 0.26 | 0 | 0 | 27 | 24.05 | 17–27 | 0.000 |
| AGOULE | 0.29 | 0.00 | 0 | 0 | 30 | 27.50 | 19–30 | 0.000 |
| B072106 | 0.29 | 0.00 | 0 | 0 | 31 | 28.50 | 20–31 | 0.000 |

## Ressalvas
- Pesos e critérios são escolhas de engenharia sem calibração empírica; o intervalo mostra a sensibilidade a elas, não a correção delas.
- Volume depositado reflete esforço de sequenciamento e interesse de grupos de pesquisa (viés de seleção), não mérito agronômico.
- Mesmo nome de cultivar não garante o mesmo material genético.
