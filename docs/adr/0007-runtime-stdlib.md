# ADR-0007 — Runtime sem dependências na Sprint 0
Status: aceito · Data: 2026-12-10
Decisão: `dependencies = []`. Dependências de desenvolvimento travadas no `uv.lock` e auditadas por pip-audit. Cada nova dependência de runtime exige ADR com licença, mantenedor e alternativa.
Consequências: superfície mínima de supply chain; LangGraph adiado (ADR-0008).
