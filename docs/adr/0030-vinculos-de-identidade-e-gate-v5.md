# ADR-0030: vínculos de identidade e gate v5 com o check `panel`

Data: 2026-12-30. Status: aceito pelo responsável. As decisões 2 e 3 da especificação foram tomadas em 2026-12-30, e a etapa 2 foi autorizada no mesmo dia. Especificação: [marker-panel.md](../specs/marker-panel.md), Etapas B e C. Decisão anterior: ADR-0029 (matrizes e QC).

## Contexto
A etapa 1 importa painéis de marcadores, mas um painel sozinho não diz que o clone genotipado é o mesmo material do clone fenotipado (R-15). O gate v4 contava como marcada qualquer chave num conjunto `markers`, sem fonte e sem identidade. Além disso, o leave-one-source-out só faz sentido se os painéis das fontes tiverem marcadores em comum.

## Decisão (etapa 2a)
1. **Vínculo automático (INV-80):** a observação vem do mesmo conjunto do painel (`publication` = id do conjunto), e a chave da cultivar é a mesma. Não grava nada: o gate calcula o vínculo a partir das tabelas.
2. **Vínculo por evidência (INV-80), `biogen markers link --file`:**
   - arquivo JSON Lines (`data/identity/links.jsonl`), com os campos `source`, `cultivar`, `panel` (SHA-256 da matriz canônica), `sample`, `evidence`, `excerpt`, `locator`, `reviewer` = `humano` e `decided` (AAAA-MM-DD);
   - a evidência é um texto guardado na camada bruta (`source_sha256`) ou um arquivo de conjunto registrado (`dataset` e `file`, lido com o hash conferido);
   - o trecho tem de estar na evidência e citar a cultivar. A amostra tem de ser desse clone no painel. A fonte tem de ser publicação do catálogo ou conjunto registrado;
   - vínculo da mesma fonte do painel é recusado, porque já é automático;
   - a máquina só confere existência e coerência. Que o trecho prova a identidade é julgamento do revisor humano, porque nome igual sozinho não é evidência;
   - limites: 1 MiB e 10.000 linhas;
   - o lote é atômico: qualquer problema e nada é gravado; os problemas vêm com linha e campo. O mesmo vínculo é ignorado, e a mesma chave (fonte, cultivar, painel) com outro conteúdo recusa o lote (INV-82);
   - auditoria `markers.linked`, com o hash do arquivo e as chaves gravadas.
3. **Gate v5 (INV-81):**
   - **marcada:** cultivar do grupo com observação verificada que tem vínculo. O vínculo vale para o par fonte e cultivar, em qualquer característica dessa fonte;
   - **elegível:** genótipo ENA ou cultivar marcada;
   - **check `panel`:** junta os painéis ligados às cultivares elegíveis marcadas do grupo. Ele exige:
     - referência idêntica, comparando nome e versão em separado;
     - matriz canônica presente e com o hash certo;
     - ≥ 1.000 marcadores comuns a todos (cromossomo, posição, ref e alt; alelos invertidos são marcadores diferentes);
   - matriz ausente ou alterada reprova o check com o pedido de reimportar; ela nunca é ignorada em silêncio;
   - o relatório mostra, por grupo, painéis, referência, marcadores comuns e o motivo de reprovação. As entradas mostram o número de painéis, de cultivares em painéis e de vínculos;
   - a impressão digital das entradas passa a cobrir painéis (hash da matriz, conjunto, referência, clones, presença da matriz) e vínculos, em vez das chaves soltas;
   - os demais limites e regras da v4 não mudam.
4. **Entrada do gate:** `markers.gate_inputs` lê `marker_panel`, `marker_clone`, `identity_link` e as matrizes canônicas. `biogen baseline assess` usa essa entrada.

## Alternativas rejeitadas
- **Vínculo pelo nome igual:** é exatamente o erro apontado por R-15.
- **Ignorar painel com matriz ausente:** mudaria a decisão sem aviso.
- **Vínculo por característica:** a identidade é do material da fonte, não da medida.
- **Comparar a referência como texto único:** nome e versão poderiam empatar por acaso.

## Consequências
- **Invariantes:** INV-80 e INV-81, com testes de unidade e contrato; INV-82 estendido aos vínculos.
- **Testes antigos do gate:** eles escreviam marcação com chaves soltas e agora passam por `tests/gate_marking.py`, que transforma as chaves num painel sintético de 1.000 marcadores com um vínculo por observação.
- **Etapa 2b (concluída em 2026-12-31):** o snapshot da API lê painéis e vínculos com o mesmo `markers.gate_inputs` do `baseline assess`, e a tela web do gate mostra painéis, referência com marcadores comuns e o problema do painel por grupo.
- **Decisão atual:** não muda: 0 painéis reais, **não treinar**.
