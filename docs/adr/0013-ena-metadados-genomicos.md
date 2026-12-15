# ADR-0013 — ENA como fonte de metadados genômicos
Status: aceito · Data: 2026-12-14 · Autorização: rede liberada pelo responsável para a API de busca do ENA (`www.ebi.ac.uk/ena/portal/api`), só leitura de metadados.

Contexto: a Sprint 4 exige um inventário genômico e fenotípico. As candidatas em docs/data.md eram GenBank/SRA (NCBI), Ensembl Plants e o hub do genoma da cana (CIRAD). Foram verificadas as duas APIs mais diretas:
- **ENA/EMBL-EBI.** Termos de uso lidos (revisão de 14/10/2026): o EBI "não impõe restrições adicionais" ao uso dos dados além das do dono original, espera atribuição e alerta para direitos de terceiros (patentes, Acesso e Repartição de Benefícios). Uso que prejudique o serviço leva a bloqueio. A documentação da busca programática (ena-docs) recomenda no máximo 10 buscas simultâneas; não exige chave nem conta. A página de políticas específicas do ENA só devolveu o aviso de cookies e não foi lida.
- **NCBI.** A página de políticas foi lida: no máximo 3 requisições por segundo, lotes grandes fora do horário comercial dos EUA, e pedido de usar os parâmetros `email` e `tool`. A página das regras das E-utilities caiu numa verificação anti-robô, que não foi contornada (mesma conduta da Europe PMC, ADR-0009). O parâmetro `email` exigiria enviar um dado pessoal do responsável.

Decisão: ENA Portal API, `GET https://www.ebi.ac.uk/ena/portal/api/search` com `result`, `query=tax_tree(4546)`, `fields` (lista fechada por tipo), `format=json` e `limit=0`.
- Só metadados. Campos de arquivo (`*_ftp`, `*_aspera`, `*_galaxy`) nunca são pedidos.
- Uma requisição por tipo (taxon, study, sample, read_run, assembly), sequencial, com intervalo mínimo de 1 s e corpo limitado a 20 MB.
- `offset` não é aceito pela API (resposta "Unsupported param offset"); `limit=0` devolve tudo. O maior corpo medido foi 2,8 MB.
- Sem `User-Agent` com dados pessoais: o cliente usa o identificador genérico do projeto.
- Atribuição: o relatório cita o ENA/EMBL-EBI e as accessions de cada registro.
- Ingestão de rede continua desligada por padrão (`BIOGEN_INGEST_NETWORK_ENABLED=false`).

Alternativas: NCBI E-utilities (adiado: termos incompletos e o `email`); Ensembl Plants e CIRAD (portais de genoma de referência, não de inventário de amostras; reavaliar quando houver necessidade de anotação).

Consequências: o inventário cobre as submissões espelhadas pelo INSDC via ENA, sem auditoria cruzada com o NCBI. O campo `cultivar` é texto livre (1669 grafias distintas em 8308 amostras, com marcadores de ausência e cruzamentos), por isso a resolução de cultivar é uma regra explícita e conservadora (spec, INV-30).
