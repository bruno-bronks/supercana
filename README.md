# Bronk’s BioGen AI — SuperCana
Sempre à frente! | Especificação inicial v0.1

Plataforma de pesquisa computacional para melhoramento vegetal, inicialmente focada em biomassa e fibras de cana-energia. Não cria cultivares biologicamente nem comprova produtividade sem experimentos.

## Início
1. Abra esta pasta no Antigravity ou Claude Code.
2. Leia AGENTS.md e START.md; execute somente a Sprint 0.
3. Confirme ambiente, licenças e orçamento antes de instalar dependências.
4. Inicialize Git local e crie repositório privado se autorizado.

## Desenvolvimento
```
uv sync --locked                       # Python 3.13, dependências travadas
uv run biogen check                    # configuração efetiva (defaults seguros)
uv run biogen route --kind code_review --risk high   # decide modelo Claude, sem chamar API
uv run python scripts/check.py         # gates: lint, tipos, testes, cobertura, bandit, pip-audit, SBOM
uv run python scripts/graphify_code.py # grafo de código local (ADR-0006)
```
Estado: Sprint 0 em andamento; ver [docs/STATUS.md](docs/STATUS.md).
