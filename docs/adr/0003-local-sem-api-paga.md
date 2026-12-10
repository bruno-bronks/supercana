# ADR-0003 — Execução local, sem API paga por padrão
Status: aceito · Data: 2026-12-10
Decisão: `BIOGEN_EXTERNAL_API_ENABLED=false` e `BIOGEN_EXTERNAL_BUDGET_MICRO_USD=0` por padrão. Qualquer chamada externa passa por `ModelRouter.authorize_call`, que reserva orçamento antes de chamar.
Consequências: com o orçamento em zero, nenhuma chamada paga é possível, mesmo que a API seja habilitada por engano.
