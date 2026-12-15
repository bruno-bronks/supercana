# ADR-0015 — Registro de hipóteses validado e priorização sob incerteza, sem otimização genética
Status: aceito · Data: 2026-12-15

Contexto: o roadmap da Sprint 6 pede "otimização de hipóteses, incerteza e revisão científica", sem critério de aceite. A Sprint 5 decidiu não treinar: não há fenótipo verificado nem matriz de marcadores. skills/INDEX.md restringe otimização genética e simulação a quando houver dados suficientes. docs/science.md exige classificar resultados (documentado, associação, hipótese, validação experimental) e registrar resultados negativos.

Decisão:
- **Registro de hipóteses** em JSONL versionado (`data/hypotheses/registry.jsonl`), validado contra o catálogo e o inventário locais (`biogen hypotheses check`). Cada hipótese traz classe, evidência que resolve localmente, fontes de incerteza de um vocabulário fechado e critério de refutação. Regras: documentado ≥ 1 publicação, associação ≥ 2, evidência só de título obriga declarar "só título"; aceitar exige revisor humano; revisão por IA chega no máximo a `reviewed-ia`; enumerados comparados exatamente; validação atômica.
- **"Otimização" = priorizar o que investigar**: `biogen prioritize` ordena cultivares com genótipo (metadado) por critérios observáveis e mede a sensibilidade aos pesos com 2000 amostras Dirichlet(1,1,1,1) de semente fixa (posto médio, intervalo 5–95%, P(top 10)). Não prevê fenótipo.
- **Revisão científica por IA** (agente `scientific-validator`), registrada em `docs/reports/scientific-review-sprint6.md`, com cada achado tratado pelo autor; achados que mudem o protocolo do gate geram nova versão, nunca edição da anterior.

Alternativas rejeitadas:
- Otimização genética ou simulação de cruzamentos: sem fenótipo e sem marcadores seria resultado fictício (science.md, critério de parada).
- Hipóteses em texto livre no Markdown: sem validação, nada impede referência inexistente ou autoaceite.
- Ranking com pesos únicos: esconderia que a ordem depende de escolhas sem calibração.

Consequências: as hipóteses ficam rastreáveis e refutáveis; a priorização expõe a incerteza em vez de um posto único. A revisão por IA não substitui especialista: nenhuma hipótese é aceita sem revisão humana, e o parceiro científico (Sprint 9) continua necessário.
