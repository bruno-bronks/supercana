# Registro de skills (carregar sob demanda)
As 30 `SKILL.md` originais compartilham um procedimento genérico (ANALYSIS.md, L2); `frontend` (Sprint 11) já nasce especializada. Carregue uma skill só quando a tarefa a exigir. Prefira o subagente indicado, que já fixa o modelo pelo tier (docs/specs/model-routing.md).

| Skill | Gatilho | Subagente / tier | Especializada? |
|---|---|---|---|
| requirements | novo requisito ou critério de aceite | architect-security / advanced | não |
| software-architect | ADR, C4, limites de componente | architect-security / advanced | não |
| threat-modeling, security-architect, appsec, ai-security | nova fronteira, integração ou diff de risco alto | architect-security / advanced | não |
| developer | mudança de código especificada | implementer / standard | não |
| test-engineering, performance | novos testes ou benchmark | test-engineer / standard | não |
| code-review | revisão de diff | implementer (standard); risco alto → architect-security | não |
| documentation | STATUS, formatação, links | doc-scribe / light | não |
| token-optimization, finops | orçamento, cache, contexto | implementer / standard | não |
| supply-chain-security, compliance | nova dependência ou licença | architect-security / advanced | não |
| scientific-validator, plant-breeding, geneticist | hipótese ou síntese científica | scientific-validator / frontier | não |
| scientific-research, agronomy, biomass, bioinformatics, data-engineering | ingestão e harmonização (S1+) | implementer / standard | não |
| knowledge-graph, graphrag | grafo científico (S2–S3) | implementer; revisão por architect-security | não |
| machine-learning, genetic-optimization, simulation | S5–S6, só com dados suficientes | scientific-validator | não |
| audit, devops | trilha, CI | implementer / standard | não |
| frontend | telas em web/, revisão no navegador (S11) | ui-engineer / standard; segurança → architect-security | sim (Sprint 11) |

Especialização (entradas, ferramentas permitidas, critério de aceite próprios) acontece na sprint em que cada skill passar a ser usada.
