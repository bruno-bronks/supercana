# ADR-0009 — OpenAlex como primeira fonte pública
Status: aceito · Data: 2026-12-10
Contexto: a Sprint 1 exige um adaptador de uma fonte pública com licença e deduplicação. Candidatas em docs/data.md: Europe PMC, PubMed, OpenAlex. A documentação da Europe PMC respondeu HTTP 403 ao acesso automatizado nesta sessão; contornar o bloqueio (trocar o User-Agent) foi recusado e não será tentado. A documentação do OpenAlex (help.openalex.org) foi lida e verificada.
Decisão: OpenAlex `GET https://api.openalex.org/works?search=…&per_page=N` como primeira fonte.
- Metadados sob CC0 (`METADATA_LICENSE = "CC0-1.0"`). A licença do conteúdo de cada obra vem de `primary_location.license` e vira `license_status` ∈ {open, other, unknown}. `unknown` significa só metadados até revisão (docs/data.md).
- Uso sem chave. Sem chave não há como gerar cobrança para o responsável. A API é medida, com cota diária gratuita; o cliente faz no máximo 5 req/s (`min_interval = 0,2 s`) e a CLI limita `per_page` a 25.
- O resumo (`abstract_inverted_index`) fica no arquivo bruto imutável, mas não é copiado para o catálogo (direitos autorais incertos).
- Ingestão de rede desligada por padrão (`BIOGEN_INGEST_NETWORK_ENABLED=false`).
Alternativas: Europe PMC (docs inacessíveis à automação; reavaliar com leitura humana); PubMed E-utilities (exige chave para taxas maiores e tem termos próprios; candidata para a Sprint 2).
Consequências: identificadores OpenAlex (`W…`) entram como chave de deduplicação junto de DOI, PMID e título+ano. Na primeira coleta real, 9 de 10 obras vieram com licença nula, logo `license_status = unknown` é o caso comum.
