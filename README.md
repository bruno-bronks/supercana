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
uv run biogen search --query "lignin structure" --mode hybrid --k 5   # lexical|vector|hybrid
uv run biogen ask --query "fiber content QTL"   # GraphRAG: citações com evidência ou abstenção (com cache)
uv run python scripts/benchmark_search.py      # benchmark comparativo (reports/benchmark-sprint3.json)
BIOGEN_INGEST_NETWORK_ENABLED=true uv run biogen ingest ena --kind all   # metadados ENA de Saccharum (rede)
uv run biogen inventory observe --file curadoria.jsonl   # observações curadas com evidência
uv run biogen inventory report   # compatibilidade e lacunas (docs/reports/inventory-sprint6.md)
uv run biogen baseline assess    # gate de suficiência e decisão (docs/reports/baseline-decision-v2.md)
uv run biogen hypotheses check   # valida data/hypotheses/registry.jsonl contra catálogo e inventário
uv run biogen prioritize         # alvos de curadoria sob incerteza (docs/reports/priorities-sprint6.md)
uv run biogen dashboard build    # dashboard estático, sem script (reports/dashboard.html)
uv run biogen export bundle      # envelope de exportação v1, sem transmissão (reports/export-v1.json)
BIOGEN_API_TOKEN=<≥32 caracteres> uv run biogen api serve   # API /v1 somente leitura em 127.0.0.1:8765
uv run biogen audit verify --anchor <âncora.json>   # cadeia, HMAC e âncora da trilha de auditoria
uv run biogen audit anchor --out <âncora.json>      # âncora; guarde-a fora desta máquina
uv run biogen backup create      # backup verificável em backups/ (sem a chave de auditoria)
uv run biogen backup verify <dir>   # manifesto SHA-256, integridade SQLite e cadeia
uv run biogen backup restore <dir> --to <pasta vazia>   # nunca sobrescreve var/
uv run biogen partner template --out modelo.csv   # modelo de dados para parceiros
uv run biogen partner check dados.csv   # verifica sem importar nem enviar
BIOGEN_INGEST_NETWORK_ENABLED=true uv run biogen curation fetch --doi <DOI>   # texto aberto do Europe PMC (rede)
uv run biogen curation text --doi <DOI> --out texto.txt   # texto normalizado para leitura
uv run biogen curation check rascunho.jsonl   # confere trechos, valores e cultivares na fonte guardada
uv run biogen curation review rascunho.jsonl --reviewer <ID>   # confirmação humana, só em terminal interativo
uv run biogen curation classify --file data/curation/classification-v2.jsonl   # classe do método e tecido das medidas antigas (só preenche nulos)
uv run python scripts/graphify_validate.py   # Graphify × oráculo ast (precisão/recall)
uv run python scripts/check.py         # gates: lint, tipos, testes, cobertura, bandit, pip-audit, SBOM
uv run python scripts/graphify_code.py # grafo de código local (ADR-0006)
```
Estado: Sprint 10 (curadoria de fenótipos publicados); ver [docs/STATUS.md](docs/STATUS.md).
