# ADR-0028: download de conjuntos abertos com allowlist fixa

Data: 2026-12-30. Status: aceito pelo responsável. A decisão 4 da especificação, de 2026-12-30, escolheu download automático com allowlist, e a implementação foi autorizada no mesmo dia. Especificação: [open-dataset-import.md](../specs/open-dataset-import.md). Decisões anteriores: ADR-0026 (registro) e ADR-0027 (importação).

## Contexto
A spec deixou para a implementação confirmar, um a um e com teste, os hosts finais de redirecionamento do Figshare (usado pelo Ag Data Commons) e do Zenodo. Em 2026-12-30 foram feitas requisições HEAD, sem credencial e sem seguir redirecionamentos, a metadados e arquivos públicos:
- **Figshare:**
  - `api.figshare.com/v2/articles/32806406` (conjunto USDA-ARS) lista um único arquivo, de genótipo (`5391_Genotype_Dosage_GWASpoly.csv`), com MD5 publicado. Isso confirma o que a spec previa: não há fenótipo nesse conjunto;
  - `ndownloader.figshare.com/files/<id>` responde **302** para uma URL **pré-assinada** em `s3-us-east-2.amazonaws.com/figshare-production-…/`. O comportamento é o mesmo num arquivo institucional do USDA e num arquivo comum do Figshare.
- **Zenodo:** `zenodo.org/records/<id>/files/<nome>?download=1` e o link `…/api/records/<id>/files/<nome>/content` respondem **200** direto, sem redirecionamento.

## Decisão (etapa 2b)
1. **Allowlist fixa no código:**
   - hosts de início: `ndownloader.figshare.com` e `zenodo.org`;
   - host de destino: `s3-us-east-2.amazonaws.com`, aceito **só** como redirecionamento vindo do ndownloader, por HTTPS, com caminho num bucket `figshare-production-…`. O host do S3 é compartilhado por qualquer cliente da AWS; sem essa regra, um redirecionamento poderia levar a um bucket de terceiros;
   - nada é acrescentado em tempo de execução. Dryad e outros repositórios continuam com download manual.
2. **Cliente seguro existente** (`ingest/http.py`):
   - IP fixado na resolução validada, anti-SSRF (endereço privado ou de loopback recusado) e corpo limitado a 50 MB;
   - o `get` ganhou o gancho opcional `redirect_ok(origem, destino)`, que valida cada redirecionamento além da allowlist;
   - nenhum cookie, token ou credencial nosso é enviado: só `User-Agent`, `Accept` e `Accept-Encoding`. Isso é verificado em teste.
3. **URL pré-assinada:** ela traz assinatura e credencial temporária emitidas pelo Figshare. Nunca vai para a saída, o recibo ou a auditoria; só o host final é registrado. A auditoria guarda a URL do manifesto.
4. **Gravação:**
   - só quando o MD5 publicado (se informado) e o tamanho e o SHA-256 do manifesto batem;
   - o arquivo é escrito num temporário da mesma pasta e ligado ao nome final por hard link, que falha se o destino existir. Nunca sobrescreve;
   - um arquivo já presente com o hash certo não é baixado de novo, e um presente com outro conteúdo é recusado.
5. **Hash pendente:** só no `fetch`, um arquivo com `sha256` e `size` nulos (e `url` presente) é baixado e conferido pelo MD5. O hash calculado é mostrado, e o arquivo não é gravado: o responsável copia o hash para o manifesto. O `register` nunca aceita pendente.
6. **Recibo e auditoria:**
   - recibo local `fetch-receipt.json` na pasta do conjunto (nome reservado no manifesto);
   - evento `dataset.fetched` com URL do manifesto, hosts, tamanho e hashes;
   - um arquivo com erro não impede os outros, e o comando sai com 5;
   - sem `BIOGEN_INGEST_NETWORK_ENABLED=true`, sai com 4 sem contatar nada.

## Alternativas rejeitadas
- **Liberar todo o S3 da região:** abriria buckets de terceiros.
- **Seguir qualquer redirecionamento dentro da allowlist:** o S3 deixaria de depender do ndownloader.
- **Gravar a URL final na auditoria:** exporia uma credencial temporária.
- **`os.replace` para gravar:** sobrescreve o destino.

## Consequências
- **Invariante:** INV-77, com testes de transporte e DNS falsos. Nenhum teste contata a internet.
- **Mudança de host:** se o Figshare passar a usar outra região ou outro host, o download falha fechado (redirecionamento recusado) até uma nova revisão desta ADR.
- **Dados reais:** nenhum arquivo real foi baixado nem registrado.
