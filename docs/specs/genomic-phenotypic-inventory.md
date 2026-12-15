# Especificação — inventário genômico e fenotípico (Sprint 4)
Requisitos: RF01 (metadados com accession, origem, data e hash), RF02 (catálogo de cultivares: identidade, sinônimos, espécie, fonte e condições de medição), RNF02 (reprodutibilidade). Decisão de fonte: [ADR-0013](../adr/0013-ena-metadados-genomicos.md). Protocolo científico: [science.md](../science.md). Aceite da sprint: **relatório de compatibilidade e lacunas**.

## Pergunta que o relatório responde
Para quais cultivares (ou acessos) de *Saccharum* existem, ao mesmo tempo, dados genômicos públicos e dados fenotípicos comparáveis (mesma característica, mesma unidade e mesma base de massa)? Onde estão as lacunas? A resposta decide a Sprint 5: sem pares genótipo × fenótipo comparáveis, **não há treino de modelo** (science.md, critério de parada).

## Escopo
- Fonte genômica: ENA Portal API (`https://www.ebi.ac.uk/ena/portal/api/search`), **só metadados**. Nenhum arquivo de leitura, sequência ou montagem é baixado; os campos de FTP/Aspera nunca são pedidos.
- Táxon: gênero *Saccharum*, `tax_id` 4546 (confirmado na própria API em 2026-12-14), com toda a subárvore (`tax_tree(4546)`).
- Tipos de registro: `taxon`, `study`, `sample`, `read_run` e `assembly`. Volumes medidos em 2026-12-14: 151, 831, 8308, 8623 e 39.
- Fonte fenotípica: (a) observações **curadas** com evidência citável; (b) menções na literatura do catálogo (títulos) que ligam um código de cultivar a uma característica do léxico. Menção não é valor medido.
- Fora do escopo: NCBI E-utilities (termos não verificáveis nesta sessão; ADR-0013), download de dados brutos, extração automática de valores por LLM, inferência de genótipo.

## Componentes
| Módulo | Função |
|---|---|
| `ingest/ena.py` | Monta a URL de busca a partir de tipos e campos fixos; valida cada registro (accession por tipo, tamanhos) e manda o inválido para a quarentena. |
| `cultivar.py` | Classifica o texto de cultivar em `named`, `missing`, `composite`, `species` ou `unresolved` e gera a chave canônica. |
| `inventory.py` | SQLite próprio (`var/inventory.sqlite`): coletas, registros ENA, observações curadas e quarentena. |
| `ingest/service.py` | `ingest_ena(kind)`: busca → bruto imutável → validação → inventário → auditoria; `replay_ena` sem rede. |
| `inventory_report.py` | Relatório determinístico (JSON + Markdown) de compatibilidade e lacunas. |

CLI: `biogen ingest ena --kind K`, `biogen ingest ena-replay --kind K --sha S`, `biogen inventory stats|observe|report`. Variável `BIOGEN_INVENTORY_PATH`. A coleta exige `BIOGEN_INGEST_NETWORK_ENABLED=true`, como na OpenAlex.

## Coleta ENA
- Uma requisição por tipo, com `limit=0` (a API não aceita `offset`; verificado) e `format=json`. Sequencial, no mínimo 1 s entre requisições (a documentação recomenda no máximo 10 buscas simultâneas; ficamos em 1).
- Limite de corpo: 20 MB por resposta (maior resposta medida: 2,8 MB). Acima disso a coleta falha sem gravar nada.
- O corpo bruto vai para `data/raw/ena/<sha256>.json` antes de qualquer interpretação (INV-13/14 valem para a ENA).
- Campos pedidos por tipo (lista fechada no código):

| Tipo | Campos |
|---|---|
| taxon | `tax_id`, `scientific_name`, `rank`, `lineage` |
| study | `study_accession`, `study_title`, `tax_id`, `scientific_name`, `first_public` |
| sample | `sample_accession`, `tax_id`, `scientific_name`, `cultivar`, `variety`, `strain`, `isolate`, `country`, `collection_date`, `tissue_type`, `dev_stage`, `study_accession` |
| read_run | `run_accession`, `sample_accession`, `study_accession`, `tax_id`, `scientific_name`, `cultivar`, `library_strategy`, `library_source`, `instrument_platform`, `base_count`, `first_public` |
| assembly | `assembly_accession`, `assembly_name`, `assembly_level`, `genome_representation`, `tax_id`, `scientific_name`, `cultivar`, `study_accession`, `sample_accession`, `base_count`, `first_created` |

- Validação de accession por tipo: estudo `PRJ[EDN][A-Z]\d+` ou `[EDS]RP\d+`; amostra `SAM[EDN][A-Z]?\d+` ou `[EDS]RS\d+`; corrida `[EDS]RR\d+`; montagem `GCA_\d{9}(\.\d+)?`; táxon `\d{1,9}`. `tax_id` deve ser inteiro. Texto de campo: no máximo 500 caracteres. Falha → quarentena com motivo e resumo limitado.

## Resolução de cultivar (núcleo da ligação)
Entrada, nesta ordem: `cultivar`, `variety` e o nome científico na forma `Saccharum hybrid cultivar X` (usa `X`, origem `taxon`). Vale a primeira fonte que não seja vazia nem `missing`. Uma classificação `composite` ou `species` no campo `cultivar` é mantida (não é substituída pelo táxon), para não esconder ambiguidade.

| Classe | Regra | Exemplos reais |
|---|---|---|
| `missing` | vazio; vocabulário de ausência do INSDC (`missing…`, `not collected`, `not applicable`, `not provided`, `restricted access`) ou começa com `unknown`; ou contém `=not collected`; ou é termo genérico sem identidade (`hybrid`, `híbrido`, `hbrido`, `mixed`, `sugarcane`, `cana`, `energy cane`) | `missing: reporting level term`, `UNKNOWN (1995: R45-P109)`, `Hbrido` |
| `composite` | cruzamento (` x `, `×`) ou mais de um código de cultivar | `F2 LA-Purple X US56-14-4`, `SP83-5077 SP80-185 …` |
| `species` | começa com `Saccharum`/`S.` ou é um epíteto de espécie | `Saccharum officinarum L.` |
| `named` | o restante | `SP80-3280`, `RB867515`, `Badila` |
| `unresolved` | sem caractere alfanumérico; chave só com dígitos (sem a sigla do programa não há identidade); ou mais de 6 palavras (descrição livre) | `099006`, `The Narenga CK1 were watered…` |

- Prefixos `Sugarcane cultivar`, `cultivar`, `cv.` e `var.` são removidos antes da classificação.
- Chave canônica (`named`): maiúsculas, só `[A-Z0-9]` (NFKD sem acento). `SP80-3280`, `SP803280` e `SP 80-3280` → `SP803280`.
- Nenhum outro casamento aproximado. Toda chave lista **todas** as grafias originais e as accessions, para revisão humana.
- Códigos de cultivar (letras + dígitos, ≥ 4 caracteres) são os únicos casados com títulos da literatura, por sequência de 1 a 3 tokens adjacentes do título normalizado. Nomes só alfabéticos (ex.: `Badila`, `China`) não são procurados em títulos: o risco de falso positivo é alto.

## Observação fenotípica curada
Formato JSONL, uma observação por linha:
`cultivar`, `trait` (id de entidade do léxico, ex. `trait:fiber`), `value` (número finito), `unit`, `basis` (`dry` | `fresh`), `environment`, `method`, `publication` (id de publicação do catálogo), `locator`, `excerpt`.

- Rejeitada (e nada é gravado do lote) se: publicação inexistente no catálogo; trecho vazio; característica fora do léxico; unidade fora da lista da característica; base ausente; valor não finito.
- O SHA-256 do trecho é gravado e conferido na leitura.
- Unidades aceitas por característica: `trait:biomass` → `t/ha`, `t/ha/yr`; `trait:fiber`, `trait:cellulose`, `trait:hemicellulose`, `trait:lignin`, `trait:sucrose` → `%`, `g/kg`. Todas as características atuais são de biomassa ou composição, por isso a base `dry` ou `fresh` é sempre obrigatória. A cultivar precisa resolver como `named`. Observação idêntica já gravada não é duplicada.
- Nenhuma observação é criada pelo assistente. O arquivo vem de curadoria humana; o sistema só valida e registra.

## Relatório (aceite)
- Entrada: inventário + catálogo + grafo. Sem rede. Saída: `reports/inventory-sprint4.json` e `docs/reports/inventory-sprint4.md` (o Markdown é versionado como evidência).
- Seções:
  1. Instantâneo: contagem por tipo, SHA-256 de cada corpo bruto, data da coleta, quarentena.
  2. Qualidade do campo cultivar: distribuição por classe e as grafias fundidas por chave.
  3. Matriz por cultivar (`named`): espécie(s), montagens, corridas por `library_strategy`, amostras, estudos, títulos da literatura que citam o código (com as características do léxico no mesmo título) e observações curadas por característica e base.
  4. Compatibilidade: genótipo = montagem, ou corrida de genoma amplo (`WGS`, `WXS`, `GBS`, `RAD-Seq`) com `library_source = GENOMIC`; expressão = `RNA-Seq` ou `miRNA-Seq` com `library_source = TRANSCRIPTOMIC`. `AMPLICON` não conta como genótipo: é dirigido a poucos genes e, nos dados reais, as 120 corridas AMPLICON da SP80-3280 eram `METAGENOMIC` (microbioma associado à planta). A primeira versão da regra contava AMPLICON e qualquer origem, e superestimava o genótipo (1010 cultivares contra 343). Par comparável = genótipo ∧ observação curada da mesma característica, unidade e base. Massa seca e fresca nunca são somadas nem comparadas.
  5. Lacunas: cultivares com genoma e sem fenótipo; cultivares brasileiras (prefixos RB, SP, IAC, CTC) com e sem dados; registros sem cultivar; características do léxico sem nenhuma observação.
  6. Decisão para a Sprint 5: número de pares comparáveis por característica. Zero pares ⇒ "não treinar" (science.md).
- Ressalvas fixas: cana comercial é híbrida e poliploide/aneuploide; nome de cultivar igual não garante mesmo material genético (acessos e clones); menção em título não é medição.

## Invariantes
- **INV-28** — A coleta ENA só pede metadados: host `www.ebi.ac.uk`, caminho `/ena/portal/api/search`, tipo e campos de listas fechadas; nenhum campo de arquivo (`*_ftp`, `*_aspera`, `*_galaxy`) jamais é pedido. O corpo bruto é gravado antes da interpretação.
- **INV-29** — Registro ENA é dado: accession validada por tipo, textos limitados; inválido vai para a quarentena e não para o inventário. Reprocessar o mesmo bruto dá o mesmo inventário (idempotente).
- **INV-30** — Resolução de cultivar conservadora: `missing`, `composite` e `species` nunca viram `named`; mesma chave ⇔ mesma sequência `[A-Z0-9]` após normalização; toda chave expõe todas as grafias de origem.
- **INV-31** — Observação só entra com publicação existente, trecho com SHA-256, característica do léxico, unidade permitida e base explícita; o lote é atômico.
- **INV-32** — O relatório é determinístico e derivado só de dados gravados; cada contagem é rastreável a accessions ou ids; par comparável exige genótipo e observação da mesma característica, unidade e base.

## Limitações conhecidas
- Só ENA. Pela parceria INSDC, o ENA espelha GenBank/SRA/DDBJ, mas a cobertura não foi auditada contra o NCBI.
- O campo cultivar é texto livre do submissor. Erros de grafia que mudam letras ou dígitos (não só pontuação) ficam como cultivares distintas.
- A literatura do catálogo tem só títulos (153). Valores fenotípicos aparecem em tabelas e texto completo, que não são coletados.
