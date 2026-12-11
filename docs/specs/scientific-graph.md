# Especificação — grafo científico persistido e validação do Graphify (Sprint 2)
Aceite do roadmap: exportação e consulta com evidências.

## Escopo
1. **Entidades** (`Entity(id, type, label)`). Toda aresta liga entidades existentes (INV-17).
2. **Versão por aresta.** Cada mudança de status incrementa `version` e anexa um item ao histórico. O histórico só cresce (INV-18).
3. **Predicado `MENTIONS`.** Liga Publication a Species ou Trait quando o termo aparece no título. É extração léxica determinística e **não é afirmação científica**: nasce `proposed` e nunca é aprovado automaticamente. `ASSOCIATED_WITH` e os demais predicados só entram com revisão humana (Sprint 6).
4. **Construção a partir do catálogo** (`biogen kg build`). Cada publicação vira uma entidade Publication com uma evidência: excerto = título, localizador = `title`, fonte = DOI, PMID ou id OpenAlex. O léxico é versionado (`LEXICON_VERSION`). O resumo nunca é usado (ADR-0009).
5. **Persistência** em SQLite separado do catálogo (`var/kg.sqlite`, ADR-0002), gravada numa transação.
6. **Exportação** em JSON canônico e GraphML (stdlib `xml.etree`).
7. **Consulta** (`biogen kg query --entity <id> [--entity <id> …]`, interseção): publicações ligadas às entidades pedidas, cada uma com evidência verificável (excerto, localizador, fonte, SHA-256). Entidade inexistente produz resposta vazia explícita, sem palpite.
8. **Validação do Graphify.** Os pares (arquivo, linha) de imports e definições (`class`/`def`) extraídos pelo Graphify são comparados com um oráculo `ast` da stdlib. O resultado são precisão e recall reais por categoria.

### Decisões do léxico
- v.1 → v.2 (2026-12-11): a revisão manual dos 10 títulos reais achou um falso negativo, "Sugar Cane Bagasse Celluloses" (plural). Plural aceito.
- "cellulosic" (cellulosic biomass/ethanol/industry) **não** conta como celulose: qualifica processo ou produto e não indica que a obra trate do teor de celulose.
- "bagasse" não é traço; resíduos e coprodutos ficam para revisão do scientific-validator.

## Invariantes novas
- INV-17 ∀ e ∈ edges • subject(e), object(e) ∈ dom entities
- INV-18 history(e) cresce a cada mudança de status; version(e) = #history(e)
- INV-19 ∀ aresta MENTIONS e • ∃ s ∈ support(e) • léxico(object(e)) casa com excerpt(s)
- INV-20 build(catálogo) é determinístico: mesma entrada, mesma exportação byte a byte; reconstruir é idempotente
- INV-21 save ∘ load = identidade (a exportação JSON é igual antes e depois da persistência)
- INV-22 todo resultado de consulta traz ≥ 1 evidência cujo SHA-256 confere

## Fora do escopo
NetworkX (dispensado: o volume atual cabe na stdlib; reavaliar na Sprint 3 com benchmark), extração por LLM, cultivares e observações (Sprint 4), GraphRAG (Sprint 3).
