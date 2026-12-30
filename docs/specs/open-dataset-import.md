# Especificação — importação de conjuntos abertos de fenótipo

- **Estado:** os quatro pontos foram decididos pelo responsável em 2026-12-30: licenças só abertas, revisão por mapeamento mais 20 linhas, recusa de BLUP e download automático com allowlist. Implementação autorizada no mesmo dia (Sprint 14). **Etapa 1 concluída em 2026-12-30:** manifesto, `dataset register`, tabela `dataset`, conjuntos como publicações válidas e `review_scope` (ADR-0026, INV-73). **Etapa 2a concluída em 2026-12-30:** mapeamento, `dataset check` com amostra e `dataset import` (ADR-0027, INV-74 a INV-76). **Etapa 2b concluída em 2026-12-30:** `dataset fetch` com allowlist fixa (ADR-0028, INV-77): hosts confirmados por requisição HEAD em 2026-12-30. A sprint está completa. Nenhum conjunto real foi baixado, registrado nem importado.
- **Base:**
  - gate v4 ([baseline-gate-v4.md](baseline-gate-v4.md), ADR-0025): seus alvos substitutos são TCH e fibra;
  - pesquisa de dados abertos de 2026-12-29, registrada em docs/STATUS.md;
  - curadoria de fenótipos publicados ([published-phenotype-curation.md](published-phenotype-curation.md));
  - modelo de dados de parceiro ([partner-proposal.md](partner-proposal.md)).
- **Fora do escopo:**
  - ler matrizes de marcadores (fica para a spec de marcadores; aqui só se registra o hash dos arquivos);
  - baixar de repositório que exige login (ex.: Dryad): nesse caso o download é manual;
  - planilhas `.xlsx`;
  - dados de parceiro sob acordo;
  - treino.

## Problema
Há conjuntos públicos com centenas de clones genotipados e fenótipos de TCH e fibra. Um exemplo é o da LSU AgCenter com o USDA-ARS (567 clones, DOI 10.1002/tpg2.20545).

Hoje só entram no inventário medidas tiradas de artigos, linha por linha e com revisão humana de cada uma. Esse fluxo não serve para tabelas com milhares de linhas. Também não existe:
- registro de licença por conjunto;
- forma de citar um conjunto de dados, que não é uma publicação do catálogo OpenAlex.

## Princípios
1. **Rede só com allowlist e sem credencial** (decisão 4).
   - `biogen dataset fetch` baixa apenas de repositórios públicos sem login, pelo cliente HTTPS seguro que já existe (`ingest/http.py`): IP fixado, anti-SSRF e redirecionamento revalidado contra a allowlist.
   - Repositórios com login (Dryad) ou fora da allowlist são baixados à mão pelo responsável, para `var/datasets/<id>/`.
   - Nos dois casos, a ferramenta só lê dessa pasta, e o SHA-256 registrado no manifesto manda.
2. **Licença antes de tudo.** Um conjunto sem licença conferida por humano não é lido.
3. **Arquivo é dado não confiável.** Nenhum texto do conjunto (README, cabeçalho, célula) é tratado como instrução.
4. **A revisão humana muda de unidade.**
   - O humano aprova o mapeamento das colunas e uma amostra de linhas, não cada linha.
   - A máquina confere cada linha contra o arquivo, byte a byte.
5. **Nada é inventado.** Campo que o conjunto não traz fica nulo. Exemplos: irrigação e idade.

## Etapa A — registro do conjunto (manifesto)
Um arquivo versionado, `data/datasets/<id>/manifest.json`, escrito pelo responsável:

| Campo | Regra |
|---|---|
| `id` | `dataset:doi:<doi>`, o identificador usado como `publication` nas observações |
| `title`, `repository`, `landing_url` | texto e URL HTTPS da página do conjunto |
| `license` | uma de `CC0-1.0`, `CC-BY-4.0`, `PDDL-1.0` ou `US-Gov-PD`; qualquer outra é recusada |
| `license_excerpt` | trecho literal da página que declara a licença, copiado pelo responsável |
| `related_publication` | DOI do artigo, se houver; serve para ligar fontes pelo ensaio |
| `files` | para cada arquivo: nome, papel (`phenotype`, `genotype`, `other`), SHA-256 e tamanho; opcionalmente a `url` de download (HTTPS) e o `md5` que o repositório publica |
| `reviewer`, `decided` | `humano` e data AAAA-MM-DD |

**Comando `biogen dataset register --manifest`:**
- confere os campos e a licença;
- confere cada arquivo do manifesto em `var/datasets/<id>/`: SHA-256 e tamanho iguais aos declarados, até 50 MB por arquivo, sem link simbólico e sem sair da pasta;
- grava o conjunto numa tabela `dataset` do inventário;
- audita `dataset.registered`.

Arquivos de genótipo só têm o hash registrado. Nada é lido deles.

**Comando `biogen dataset fetch --manifest`** (opcional; decisão 4):
- **o que baixa:** só arquivos com `url` cujo host está na allowlist fixa do código: `ndownloader.figshare.com` (Figshare e Ag Data Commons) e `zenodo.org`. O único redirecionamento aceito é o do ndownloader para o bucket de produção do Figshare em `s3-us-east-2.amazonaws.com`, confirmado em 2026-12-30 (ADR-0028). Nada é adicionado em tempo de execução.
- **como baixa:** sem cookie, token ou credencial; até 50 MB por arquivo, em memória; gravação atômica em `var/datasets/<id>/`.
- **como confere:** o `md5` do repositório, quando informado, e o SHA-256 calculado. O resultado sai num recibo (`fetch-receipt.json`, local).
- **quando o SHA-256 está vazio:** o comando só mostra o hash calculado. O responsável o copia para o manifesto depois de conferir.
- **arquivo já existente:** nunca é sobrescrito sem conferir o hash.
- **auditoria:** `dataset.fetched`, com URL, host, tamanho e hashes.

**Efeito na validação:** os ids registrados entram no conjunto de publicações válidas. É só por isso que uma observação pode citar um conjunto.

## Etapa B — mapeamento e verificação
Outro arquivo versionado, `data/datasets/<id>/mapping.json`, escrito pelo responsável ou rascunhado pelo assistente.

**O que ele declara, para um arquivo de fenótipo:**
- **formato:** CSV ou TSV em UTF-8, com delimitador e linha de cabeçalho;
- **coluna de cultivar** e colunas de contexto: `site`, `year`, `trial`, `cycle`, `replicates`, `age_months`, `irrigation`. Cada uma é nula ou constante declarada; uma constante precisa de um trecho literal da documentação do conjunto que a justifique;
- **uma entrada por característica:**
  - coluna do valor;
  - `trait`, `unit`, `basis`, `tissue`, `method_class`;
  - `method`, a descrição literal;
  - trecho literal da documentação que define a coluna, a unidade e o método.
- **natureza do valor (`value_kind`):**
  - `plot`: valor da parcela;
  - `entry-mean`: média do clone num ensaio, com o número de repetições;
  - `across-env`: estimativa entre ambientes (BLUP, BLUE, valor genotípico).

**Comando `biogen dataset check --mapping`.** Não grava nada. Para cada linha, ele:
- confere que o arquivo e o hash batem com o manifesto;
- monta a observação aplicando as mesmas regras do inventário: léxico, unidades, base, classe e tecido (INV-67, INV-72);
- confere que o valor gravado aparece literalmente na linha;
- classifica a cultivar: código não reconhecido vai para quarentena, com motivo;
- recusa `across-env`: o gate usa a média por clone em cada ensaio, e um BLUP entre ambientes já misturou ambientes e encolheu as diferenças.

Ao final, ele relata contagens por característica, linhas em quarentena por motivo e grupos do gate afetados. Também gera uma **amostra para revisão**: 20 linhas sorteadas com semente fixa, mostradas literalmente ao lado da observação montada.

## Etapa C — importação
**Comando `biogen dataset import --mapping --reviewer humano`.** Só funciona depois de o responsável ler a amostra. É atômico: ou grava tudo, ou nada.

**Como cada observação é gravada:**
- `publication` = id do conjunto;
- `locator` = `arquivo:linha N`;
- `excerpt` = a linha literal do arquivo;
- `drafted_by` = `dataset`, um valor novo;
- `reviewer` = `humano`, com `review_scope` = `mapping`, um campo novo;
- verificada (`verified`) só se a linha bate com o arquivo registrado.

**Duplicação:**
- o hash de conteúdo é o mesmo da curadoria, então reimportar grava 0;
- `plot` vira `entry-mean` por (clone, ensaio, ano, ciclo): média das parcelas com n = número de parcelas, registrada como observação derivada. A linha literal de cada parcela fica no trecho.

**Auditoria:** evento `dataset.imported`, com os SHA-256 do manifesto, do mapeamento e dos arquivos, mais as contagens.

**Ligação com artigos:** o ensaio (local, ano, identificador) liga o conjunto ao artigo que o descreve. Pela regra R-18 do gate, os dois contam como **uma** fonte.

## Segurança (ameaças e controles)
| Ameaça | Controle |
|---|---|
| arquivo trocado depois do registro | SHA-256 conferido em cada comando |
| download desviado (SSRF, redirecionamento para host interno ou fora da lista) | allowlist fixa; cada redirecionamento revalidado; IP privado ou de loopback recusado (`policy.py`) |
| arquivo baixado diferente do publicado | `md5` do repositório, quando houver, e SHA-256 fixado no manifesto por humano |
| arquivo fora da pasta | caminho resolvido dentro de `var/datasets/<id>/`; link simbólico e `..` recusados |
| arquivo enorme, linha gigante | 50 MB por arquivo, 1.000.000 de linhas, 64 KB por linha, 2.000 caracteres por campo |
| injeção de instruções no texto do conjunto | texto nunca vira instrução nem comando; vai só para o trecho literal |
| injeção de fórmula ao exportar CSV | não se aplica hoje: conferido em 2026-12-30, o projeto não tem exportação CSV (`export.py` só gera JSON). Qualquer exportação CSV futura tem de escapar células iniciadas por `=`, `+`, `-` e `@` |
| licença incompatível | lista fechada; NC e ND recusadas; sem licença declarada, não entra |
| codificação maliciosa | só UTF-8 estrito; BOM aceito e removido; bytes nulos recusados |

## Invariantes
- **INV-73:** nenhum arquivo é lido sem manifesto registrado com licença da lista fechada, revisor humano e SHA-256 igual ao do disco.
- **INV-77:** `dataset fetch` só contata hosts da allowlist fixa (redirecionamentos incluídos), sem credencial, e nunca grava fora da pasta do conjunto nem sobrescreve arquivo com hash diferente.
- **INV-74:** cada observação importada aponta para arquivo, linha e trecho literal, e o valor aparece no trecho.
- **INV-75:** `across-env` nunca é importado; `plot` só entra agregado por clone e ensaio.
- **INV-76:** a importação é atômica e idempotente, e nunca altera observações de outras fontes.

## Conjuntos candidatos (só depois de conferir a licença)

| Conjunto | Licença vista em 2026-12-29 | Situação |
|---|---|---|
| USDA-ARS, 397 acessos (DOI 10.15482/USDA.ADC/32806406.v1) | CC0 no registro do catálogo | confirmado em 2026-12-30 pela API pública do Figshare: um único arquivo, de genótipo (`5391_Genotype_Dosage_GWASpoly.csv`, MD5 publicado). Não há fenótipo para importar |
| LSU AgCenter e USDA-ARS Houma (DOI 10.1002/tpg2.20545) | não conferida: a página do Ag Data Commons deu erro 403 | o responsável abre no navegador e confere |
| Univ. de Tóquio, Dryad 10.5061/dryad.0rxwdbs8p | não informada na página | bloqueado até conferir; os valores são genotípicos entre ambientes (`across-env`), então seriam recusados |
| CONICET, Dryad 10.5061/dryad.mv88m | não informada | bloqueado até conferir; não traz TCH nem fibra dos alvos |

## Testes (TDD)
- **Unidade e propriedade:**
  - validação do manifesto (licença, hash, caminhos);
  - montagem da observação a partir do mapeamento;
  - valor no trecho;
  - agregação de parcelas (média e n);
  - quarentena;
  - semente da amostra.
- **Contrato:** os três comandos (saída JSON, códigos de saída, auditoria), cada um com um conjunto sintético pequeno.
- **Adversariais:**
  - arquivo trocado, link simbólico, `..`, arquivo grande demais;
  - linha com bytes nulos;
  - célula com texto de instrução;
  - licença NC;
  - `across-env` disfarçado;
  - download redirecionado para fora da allowlist ou para IP privado;
  - `md5` divergente.
- **Rede:** os testes do `fetch` usam servidor local falso. Nenhum teste contata a internet.
- **Propriedade:** reimportar é idempotente, e a ordem das linhas não muda o resultado.
- **Integração:** importar um conjunto sintético altera o grupo certo do gate v4 e nenhum outro.
- **Mutação:** nos módulos novos.

## Entregas (duas etapas, uma sprint)
1. **Etapa 1:**
   - manifesto e registro (`dataset register`, tabela `dataset`);
   - publicações válidas passam a incluir conjuntos;
   - `drafted_by = dataset` e `review_scope`;
   - ADR-0026.
2. **Etapa 2:**
   - mapeamento, `dataset check` com amostra e `dataset import`;
   - `dataset fetch` com allowlist;
   - documentação sincronizada.

A primeira importação real só acontece depois da sprint, com um conjunto cuja licença o responsável conferiu.

## Decisões do responsável (2026-12-30)
1. **Licenças:** só CC0-1.0, CC-BY-4.0, PDDL-1.0 e domínio público do governo dos EUA. NC e ND ficam fora.
2. **Revisão:** mapeamento de colunas mais amostra sorteada de 20 linhas. A máquina confere todas as linhas contra o arquivo.
3. **Valores entre ambientes (BLUP, BLUE, valor genotípico):** recusados.
4. **Download:** automático, com allowlist fixa para repositórios públicos sem login. O manual continua valendo para os demais. Esta foi a única escolha diferente da recomendação.
