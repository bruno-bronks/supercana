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
uv run biogen catalog stats            # catálogo local
BIOGEN_INGEST_NETWORK_ENABLED=true uv run biogen ingest openalex --query "energy cane biomass" --per-page 10
uv run biogen ingest replay --raw <sha256>   # reprocessa um bruto, sem rede (idempotente)
uv run biogen kg build                 # grafo científico a partir do catálogo
uv run biogen kg query --entity species:saccharum_spp --entity trait:cellulose
uv run biogen kg export --format graphml --out var/kg.graphml
uv run python scripts/graphify_validate.py   # Graphify × oráculo ast (precisão/recall)
uv run python scripts/check.py         # gates: lint, tipos, testes, cobertura, bandit, pip-audit, SBOM
uv run python scripts/graphify_code.py # grafo de código local (ADR-0006)
```
Estado: Sprint 2 (grafo científico e validação do Graphify); ver [docs/STATUS.md](docs/STATUS.md).
