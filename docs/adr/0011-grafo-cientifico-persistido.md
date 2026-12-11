# ADR-0011 — Grafo científico em SQLite, extração léxica e NetworkX adiado
Status: aceito · Data: 2026-12-11
Contexto: a Sprint 2 exige exportação e consulta com evidência. O ADR-0002 previa NetworkX na Sprint 2. O catálogo tem dezenas de publicações; as únicas evidências disponíveis são metadados (título), sem texto completo licenciado.
Decisão:
- O grafo continua no domínio `biogen.kg` (stdlib), com entidades, versão e histórico por aresta. A persistência fica em `var/kg.sqlite`, separada do catálogo.
- A primeira fonte de arestas é extração léxica determinística no título (`MENTIONS`), sempre `proposed`. Coocorrência no título não é associação científica e não é promovida automaticamente.
- NetworkX fica adiado: travessias de profundidade ≤ 2 sobre poucas centenas de nós não justificam a dependência de runtime (ADR-0007). Reavaliar com o benchmark da Sprint 3.
- GraphML é gerado com `xml.etree` para abrir em ferramentas externas (Gephi, yEd) sem dependência.
Alternativas: extração por LLM (custo, não determinismo e risco de alucinação; só com orçamento, avaliação e revisão — Sprint 3/6); NetworkX já (dependência sem ganho medido).
Consequências: o grafo responde "quais publicações mencionam X e Y" com evidência verificável, mas não responde "X causa Y". O léxico precisa de revisão especializada antes de ampliar (scientific-validator).
