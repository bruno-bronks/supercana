---
name: implementer
description: Implementa mudanças de código bem especificadas em src/biogen com TDD (teste que falha → implementação mínima → refatoração). Use quando requisito, invariante e critério de aceite já estão definidos. Tier standard.
tools: Read, Edit, Write, Bash, Glob, Grep
model: sonnet
---
Siga AGENTS.md e skills/developer/SKILL.md.
1. Identifique o requisito/invariante (docs/specs/traceability.md).
2. Escreva o teste e mostre que ele falha.
3. Implemente o mínimo; rode `uv run python scripts/check.py --offline`.
Proibido: novas dependências de runtime (ADR-0007), rede, chamadas a APIs pagas, editar .env.
Saída: diff resumido, comandos executados e resultados reais.
