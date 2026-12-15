# ADR-0014 — Gate de suficiência pré-registrado; sem código de treino até o gate abrir
Status: aceito · Data: 2026-12-15

Contexto: a Sprint 5 pede um "baseline preditivo somente se dados suficientes", com aceite em "validação independente ou decisão de não treinar" (RF08). O critério de parada de docs/science.md proíbe modelo preditivo fictício. O inventário da Sprint 4 tem 0 observações fenotípicas verificadas e 0 pares genótipo × fenótipo comparáveis. Além disso, "genótipo" no inventário significa só que existem dados de sequência na ENA (metadado): não existe matriz de marcadores chamada localmente, e chamar variantes em cana poliploide exigiria baixar leituras e um pipeline especializado.

Decisão:
- Implementar o gate como função pura e determinística (`biogen.baseline_gate.assess`) sobre o relatório da Sprint 4, as observações e um conjunto de cultivares com marcadores, com protocolo versionado e pré-registrado em [specs/baseline-gate.md](../specs/baseline-gate.md): 30 cultivares com genótipo e fenótipo no mesmo grupo (característica, unidade, base), 3 publicações, 2 publicações-dobra com ≥ 5 cultivares, 30 cultivares com marcadores, validação leave-one-publication-out contra a média do treino, RMSE e Spearman.
- Registrar a decisão em JSON e Markdown com SHA-256 das entradas e um evento de auditoria `baseline.assessed`.
- **Não escrever código de treino** nesta sprint. Ele só será escrito, por nova ADR e com revisão científica, quando o gate abrir. Fonte de marcadores: nenhuma implementada (valor vazio, declarado no registro).

Alternativas rejeitadas:
- Treinar um modelo com fenótipo de títulos ou com valores sintéticos: violaria o critério de parada e a regra de não inventar dados.
- Usar o volume de corridas da ENA como "feature genômica": mede esforço de sequenciamento, não genótipo; produziria associação espúria.
- Implementar o pipeline de treino agora, só testado com dados sintéticos: código sem uso real, sem como validar escolhas de modelo (YAGNI).

Consequências: a Sprint 5 fecha com a decisão "não treinar", reprodutível e auditável, e com uma lista priorizada de cultivares para a curadoria fenotípica. Os limites são decisões de engenharia provisórias, não derivadas de literatura; a revisão científica fica para a Sprint 6 e qualquer mudança gera nova versão do protocolo. Abrir o gate exige duas frentes independentes: curadoria humana de fenótipos com fonte e uma fonte local de marcadores (por exemplo, painel de SNP publicado com licença compatível), ambas fora do que existe hoje.
