# Especificação — Curadoria de fenótipos publicados (Sprint 10)

Pedido do responsável (2026-12-21): "curadoria de biomassa seca", depois do fim do roadmap. Requisitos ligados: RF02, RF08, RNF01, RNF02, RNF05. Lacuna: 0 observações fenotípicas verificadas; o gate v2 exige contexto de ensaio, que o inventário ainda não guarda ([decisão de baseline v2](../reports/baseline-decision-v2.md)).

Decisões do responsável (2026-12-21):
- **Extração:** o assistente rascunha medidas a partir de textos de acesso aberto guardados localmente; o sistema só aceita trecho que existe literalmente no texto guardado; nada entra no inventário sem confirmação humana, linha a linha. Isto substitui, só neste fluxo, a regra "nenhuma observação é criada pelo assistente" (ADR-0019).
- **Rede:** OpenAlex (catálogo) e Europe PMC (texto completo, só acesso aberto), com termos genéricos. Nenhum dado privado ou do responsável é enviado.
- **Escopo:** biomassa e composição (fibra, celulose, hemicelulose, lignina). Sacarose fica fora.

## Critério de aceite proposto
1. O inventário guarda contexto de ensaio e procedência por observação, sem mudar o hash das observações v1, e o gate lê esse contexto do inventário (teste de integração).
2. Adaptador Europe PMC e consulta OpenAlex por DOI, com allowlist e testes sem rede; ao menos uma coleta real pequena registrada na camada bruta.
3. Conversão JATS → texto segura (sem entidades nem recursos externos) e determinística.
4. `biogen curation check` e `biogen curation review` com testes; `review` recusa sessão não interativa.
5. Rascunho real, feito pelo assistente sobre artigos reais, com `check` aprovado em todas as linhas. Os números saem como forem; nada é importado sem a revisão do responsável.
6. Gates aprovados localmente ou no CI, documentação sincronizada.

## Fluxo
1. `biogen curation search --query Q [--page-size N]` (rede): busca no Europe PMC e lista candidatos com `eligible`. Não grava texto.
2. `biogen curation fetch --doi D` (rede): procura o DOI no Europe PMC; exige `isOpenAccess = Y`, `inEPMC = Y`, PMCID e licença `cc*`; baixa o XML (`/{PMCID}/fullTextXML`) para a camada bruta (`europepmc`); cataloga a publicação na OpenAlex (`filter=doi:`); registra a fonte no inventário (publicação, DOI, PMCID, licença, SHA-256 do bruto, data).
3. `biogen curation text --doi D --out F` (sem rede): grava o texto normalizado para leitura.
4. O assistente escreve o rascunho JSONL (`var/curation/drafts/`), uma medida por linha.
5. `biogen curation check F` (sem rede): relata problemas por linha; não grava nada.
6. `biogen curation review F --reviewer NOME` (sem rede): só em terminal interativo. Mostra cada linha aprovada pelo `check` com publicação, trecho e localização; o responsável responde `s` (confirma), `n` (rejeita), `p` (pula) ou `q` (encerra). As confirmadas entram no inventário num único lote, com revisor e data. Linha já registrada é informada e não repetida.

## Rascunho (JSONL, uma medida por linha)
| Campo | Regra |
|---|---|
| `cultivar`, `trait`, `value`, `unit`, `basis`, `method`, `publication`, `locator`, `environment` | como na observação v1 (INV-31) |
| `excerpt` | trecho literal do texto guardado; contém a cultivar e o valor |
| `unit_excerpt` | trecho literal que sustenta unidade e base (ex.: título da tabela) |
| `cycle`, `age_months`, `irrigation`, `site`, `year`, `replicates`, `trial` | contexto do gate; `null` quando o artigo não informa (nunca inventado) |
| `context_excerpt` | trecho literal, ou lista de 1 a 5 trechos literais, que sustenta o contexto; obrigatório se algum campo de contexto não for `null`; guardado no inventário como JSON quando é lista |
| `source_sha256` | SHA-256 do XML bruto da publicação |
| `drafted_by` | `assistant` ou `human` |

Regras do `check`, além das da v1:
- Campos exatamente estes; tipos JSON corretos; trechos e `environment` até 2000 caracteres, demais textos até 200; trechos com ao menos 10; até 5000 linhas por rascunho.
- Característica em biomassa ou composição; biomassa só em base `dry`. Composição expressa em relação a uma fração (ex.: lignina em % da FDN) não é base seca nem fresca: não é rascunhada, porque o `check` não tem base para ela e o escopo não inclui conversão. `%` até 100, `g/kg` até 1000, valor ≥ 0.
- Contexto: `cycle` 1–50, `year` 1900–2100, `replicates` 1–1000 (inteiros), `age_months` > 0, `irrigation` ∈ {`yes`, `no`, `partial`}.
- A fonte existe no inventário, pertence à mesma publicação e o SHA-256 do bruto confere.
- Os três trechos são subsequências literais do texto normalizado (espaços colapsados; nenhuma outra transformação).
- O valor aparece como número no `excerpt` (ponto ou vírgula decimal; comparação decimal exata) e a cultivar aparece no `excerpt` (1 a 3 tokens adjacentes com a mesma chave). Valor derivado (média calculada, conversão de unidade) não passa: o rascunho só copia números escritos.

## Texto normalizado (JATS)
XML de até 20 MB. Recusado se tiver declaração `<!ENTITY` ou subconjunto interno no `DOCTYPE`; a DTD externa nunca é buscada. Saída: uma linha por título, parágrafo, legenda e linha de tabela (células separadas por ` | `), em ordem do documento, espaços colapsados. Mesma entrada, mesma saída.

## Rede
Hosts: `www.ebi.ac.uk` (só caminhos `/europepmc/webservices/rest/`) e `api.openalex.org`. Mesmo cliente seguro das sprints anteriores (IP fixado, tamanho máximo, espaçamento). A documentação web do Europe PMC recusou acesso automatizado (403) em 2026-12-21; o formato foi conferido numa resposta real da API (campos `pmcid`, `doi`, `isOpenAccess`, `inEPMC`, `license`; PMCID inexistente devolve 500). Termos de uso e limites de taxa do Europe PMC não foram lidos: a coleta fica pequena (uma publicação por comando) e espaçada. O texto completo exige `Accept: application/xml` (com `application/json` a API devolve 406); o cliente só aceita esses dois tipos.

**TLS.** Nesta máquina um proxy corporativo de inspeção TLS reassina os certificados com uma CA cujo Basic Constraints não é crítico, e o Python 3.13 recusa a cadeia por `VERIFY_X509_STRICT`. Decisão do responsável (2026-12-21): `BIOGEN_TLS_RELAX_X509_STRICT=true` desliga só essa verificação estrita, só nos comandos `biogen curation`; verificação de cadeia, de nome do host e `CERT_REQUIRED` continuam. O padrão é estrito. Registrado na ameaça T13.

## Invariantes
- **INV-56** — Observação curada só entra no inventário depois de `check` sem problemas e de confirmação humana interativa, com revisor e data gravados.
- **INV-57** — Todo trecho de observação curada é subsequência literal do texto normalizado de uma fonte guardada cujo SHA-256 confere; o valor e a cultivar aparecem no `excerpt`.
- **INV-58** — A conversão JATS não expande entidades nem acessa recursos externos e é determinística.
- **INV-59** — Texto completo só é guardado de publicação com acesso aberto, presente no Europe PMC e com licença `cc*`; a rede só alcança os hosts e caminhos da lista.
- **INV-60** — O hash de conteúdo das observações v1 não muda; observação sem contexto completo entra, mas não conta como "com contexto" no gate.

## Ameaças
- **T38** — Valor inventado ou atribuído à cultivar errada pelo assistente (alucinação, coluna trocada em tabela). Controles: trechos literais conferidos por máquina, valor e cultivar no trecho, confirmação humana, `drafted_by` gravado. Resíduo: atribuição errada dentro de um trecho verdadeiro só é pega pela revisão humana.
- **T39** — Confirmação feita pelo próprio assistente. Controles: `review` exige terminal interativo, revisor e data gravados, evento de auditoria. Resíduo: um agente local com pseudo-terminal conseguiria contornar; o controle é de processo (AGENTS.md), não criptográfico.
- **T40** — XML hostil (expansão de entidades, XXE, tamanho) e instrução embutida no texto do artigo lida pelo assistente. Controles: recusa de entidades e subconjunto interno, limite de tamanho, texto tratado como dado, rascunho conferido por máquina.

## Fora do escopo
Artigos sem acesso aberto, PDF, OCR, sacarose, conversão de unidades, fusão de observações, novo treino e importação de dados de parceiros.
