# Especificação formal preliminar (estilo Z, não verificada por provador)
Tipos: EVIDENCE, EDGE, RUN, SOURCE. Estado: evidence ⊆ EVIDENCE; edges ⊆ EDGE; support: EDGE → ℙ EVIDENCE; spent, budget ∈ ℕ; allowedTools ⊆ TOOL.
Invariantes: ∀ e ∈ edges • support(e) ≠ ∅ ∧ support(e) ⊆ evidence; spent ≤ budget; publishedClaims ⊆ verifiedClaims; executedTools ⊆ allowedTools.
AddEdge(e,s): pre s ⊆ evidence ∧ s ≠ ∅; post edges′ = edges ∪ {e} ∧ support′(e)=s. Charge(n): pre spent+n ≤ budget; post spent′=spent+n. Caso contrário: negar execução sem alteração de estado. PublishClaim: pre fonte verificável e status aprovado; post registrar versão e auditoria.
Traduzir invariantes em testes Hypothesis e constraints. Revisar notação e verificar formalmente antes de alegar prova.
