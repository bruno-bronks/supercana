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

## Sprint 3
- Catálogo ampliado de 10 para 153 publicações com 6 buscas OpenAlex (`energy cane`, `Saccharum spontaneum`, `sugarcane bagasse lignin`, `sugarcane fiber content`, `sugarcane biomass yield`, `Saccharum officinarum genome`; 25 por página). Foram 143 inserções, 7 duplicatas, nenhuma quarentena e nenhum conflito.
- Títulos iguais com DOIs diferentes continuam separados por desenho (INV-12): artigo × dataset no figshare e artigo × capítulo de livro são obras distintas.
- Corpus do benchmark congelado em `benchmarks/sprint3/corpus.jsonl` (153 linhas, SHA-256 `7d96b7ec…9d955`, metadados CC0). Contém id OpenAlex, DOI, PMID, título, ano, tipo, licença dos metadados e URL de origem. Não contém resumo.
- `var/cache.sqlite` (cache de respostas) é derivado e descartável.

## Sprint 4
- Fonte genômica: ENA Portal API, só metadados (ADR-0013). Coleta de 2026-12-14 para `tax_tree(4546)`: 151 táxons, 831 estudos, 8308 amostras, 8623 corridas e 39 montagens; nenhuma quarentena. Brutos em `data/raw/ena/` (SHA-256 no relatório).
- Inventário em `var/inventory.sqlite` (`BIOGEN_INVENTORY_PATH`): coletas, registros, quarentena e observações curadas. Derivado e reprodutível pelo `ingest ena-replay`; fora do Git.
- Conjuntos abertos de fenótipo (Sprint 14, ADR-0026): o manifesto versionado fica em `data/datasets/<id>/manifest.json`, e os arquivos ficam em `var/datasets/<slug do DOI>/` (`BIOGEN_DATASETS_DIR`), fora do Git e do backup. Eles são recuperáveis pelo DOI e conferidos pelo SHA-256 do manifesto. O registro (`biogen dataset register`) fica na tabela `dataset` do inventário e é imutável. O mapeamento de colunas (`mapping.json`, ADR-0027) é conferido por `biogen dataset check` e gravado por `biogen dataset import`, com revisão por mapeamento e amostra. `biogen dataset fetch` (ADR-0028) baixa só de `ndownloader.figshare.com` e `zenodo.org` e deixa o recibo local `fetch-receipt.json` na pasta do conjunto.
- Matrizes de marcadores (Sprint 15, ADR-0029): o mapeamento versionado fica em `data/datasets/<id>/markers.json`. `biogen markers check` aplica o QC sem gravar; `biogen markers import` grava a matriz canônica em `var/markers/<slug do DOI>/<sha256>.tsv` (`BIOGEN_MARKERS_DIR`), fora do Git e do backup porque é derivada e reprodutível, e registra as tabelas `marker_panel` e `marker_clone` do inventário. Os vínculos de identidade por evidência (ADR-0030) ficam versionados em `data/identity/links.jsonl` e são gravados por `biogen markers link` na tabela `identity_link`; o vínculo do mesmo conjunto é automático e não é gravado.
- O campo `cultivar` é texto livre: 1412 chaves nomeadas, 106 delas com mais de uma grafia; 3347 amostras sem cultivar identificada. Regras em [specs/genomic-phenotypic-inventory.md](specs/genomic-phenotypic-inventory.md).
- Observações fenotípicas: formato JSONL de curadoria humana; nenhuma registrada até agora. Nenhum valor é extraído ou criado pelo assistente.
- Relatório versionado: [reports/inventory-sprint4.md](reports/inventory-sprint4.md). O JSON completo (`reports/inventory-sprint4.json`) é gerado e fica fora do Git.

## Sprint 9
- Modelo de dados de parceiro v1 (CSV) e verificador local em [specs/partner-proposal.md](specs/partner-proposal.md). Nada é importado.
- `dados-parceiros/` e `propostas/` ficam fora do Git e do `biogen backup`. Nenhum dado de parceiro foi recebido.

## Sprint 10
- Fonte de texto completo: Europe PMC (ADR-0019), só artigos com acesso aberto, presentes no Europe PMC, com PMCID e licença `cc*` (inclusive NC). XML JATS guardado em `data/raw/europepmc/`; a publicação é catalogada pela OpenAlex por DOI. Termos de uso do Europe PMC não lidos (documentação recusou acesso automatizado); coleta de uma publicação por comando.
- Inventário: tabela `source` (bruto, publicação, DOI, PMCID, licença, data) e colunas de contexto de ensaio e procedência em `observation`, por migração aditiva. Observações v1 mantêm o hash (INV-60).
- A regra da Sprint 4 "nenhum valor é extraído pelo assistente" muda só neste fluxo: o assistente rascunha, o `check` confere cada trecho na fonte, e só o humano confirma (`biogen curation review`). Rascunhos e textos ficam em `var/curation/`, fora do Git.
- Coleta de 2026-12-21: 5 artigos, 80 linhas rascunhadas de 1 deles, 0 observações confirmadas. Registro: [reports/curation-sprint10.md](reports/curation-sprint10.md).
