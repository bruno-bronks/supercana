# Dados e proveniência
Fontes candidatas: https://www.ncbi.nlm.nih.gov/genbank/ ; https://www.ncbi.nlm.nih.gov/sra ; https://pubmed.ncbi.nlm.nih.gov/ ; https://www.ebi.ac.uk/europepmc/ ; https://openalex.org/ ; https://plants.ensembl.org/ ; https://sugarcane-genome.cirad.fr/ ; https://www.embrapa.br/ ; https://www.ridesa.com.br/ . Endpoints, disponibilidade, termos e limites devem ser verificados antes de ingestão. Não baixar genomas brutos em massa inicialmente.
Modelo mínimo: publication(id, doi, pmid, title, source_url, license, retrieved_at, hash); cultivar(id, name, species, aliases); observation(id, cultivar_id, trait, value, unit, basis, environment, method, publication_id); evidence(id, source_id, locator, excerpt, hash); edge(id, subject, predicate, object, evidence_id, status); run(id, config_hash, dataset_version, code_commit, status, tokens, cost).
Camadas raw imutável → staging/quarentena → curated. Licença desconhecida: metadados somente até revisão. Dados privados de parceiros separados. DVC opcional; manifests com SHA256, origem e versões. Respeitar rate limits e direitos autorais. Não versionar grandes arquivos no Git.

## Implementado na Sprint 1
- Fonte ativa: OpenAlex (ADR-0009). Metadados CC0. `license_status` vem de `primary_location.license`: open (qualquer código `cc*`, inclusive NC/ND), other (qualquer outra licença declarada, inclusive `public-domain`) ou unknown (nula). Refinar NC/ND e domínio público antes de reutilizar texto completo (pendência).
- Bruto imutável: `data/raw/<fonte>/<sha256>.json`, escrito uma vez (arquivo temporário e troca atômica), com `manifest.jsonl`. A leitura verifica o hash (INV-13).
- Catálogo SQLite `var/catalog.sqlite`: `ingest_run`, `publication` (DOI, PMID e id OpenAlex únicos), `publication_alias`, `sighting` (proveniência: run × publicação × bruto) e `quarantine` (motivo + payload limitado).
- Deduplicação nesta ordem: DOI → PMID → id OpenAlex/alias → título normalizado + ano compatível. A fusão só preenche campos nulos; conflito de identificadores vai para a quarentena (INV-12, INV-16).
- Resumos não entram no catálogo. Ficam só no bruto.
- `data/raw/` e `var/` não são versionados.
