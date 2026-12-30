# ADR-0026: registro de conjuntos abertos de fenótipo e revisão por mapeamento

Data: 2026-12-30. Status: aceito pelo responsável. As quatro decisões da especificação foram respondidas em 2026-12-30, e a implementação foi autorizada no mesmo dia. Especificação: [open-dataset-import.md](../specs/open-dataset-import.md).

## Contexto
- **O que falta ao gate v4:** dados com genótipo e alvo substituto (TCH e fibra). Esses dados existem em conjuntos abertos (Figshare, Zenodo, Dryad), mas não em artigos.
- **Por que a curadoria atual não serve:** ela revisa linha a linha um trecho de artigo. Um conjunto tem milhares de linhas, e revisar cada uma não é viável.
- **O que precisa existir antes de importar:** cada conjunto tem de ter licença conferida, arquivo fixado por hash e revisor humano registrado.

## Decisão (etapa 1)
1. **Manifesto do conjunto:**
   - fica em `data/datasets/<id>/manifest.json` e é escrito pelo responsável;
   - o id tem a forma `dataset:doi:<doi>`;
   - a licença vem de uma lista fechada: CC0-1.0, CC-BY-4.0, PDDL-1.0 ou domínio público do governo dos EUA. NC e ND são recusadas. O manifesto traz também um trecho literal da licença;
   - o revisor tem de ser `humano`;
   - cada arquivo declara nome simples, papel, SHA-256 e tamanho, com limite de 50 MB. URL HTTPS e MD5 são opcionais, para o download da etapa 2.
2. **Comando `biogen dataset register --manifest`:**
   - não usa rede;
   - valida o manifesto inteiro;
   - confere cada arquivo em `BIOGEN_DATASETS_DIR/<slug do DOI>/`. Recusa link simbólico (no arquivo ou na pasta), recusa arquivo acima do limite antes de calcular o hash, e exige tamanho e SHA-256 iguais aos declarados;
   - grava o conjunto na tabela `dataset` do inventário. O registro é imutável: o mesmo id com outro manifesto é recusado. Repetir o registro é idempotente;
   - cada execução bem-sucedida audita `dataset.registered`. Uma recusa (saída 2, `invalid`) não grava nada nem audita (INV-73).
3. **Publicação válida:** um conjunto registrado entra no conjunto de publicações válidas do `inventory observe`.
4. **Escopo da revisão:**
   - nova coluna `review_scope`, fora do hash de conteúdo, como o revisor: `NULL` quer dizer revisão linha a linha, `mapping` quer dizer revisão por mapeamento de colunas e amostra;
   - `drafted_by = dataset` exige `review_scope = mapping`, e vice-versa;
   - `mapping` exige publicação `dataset:doi:`.

   O fluxo de rascunho de artigos (`curation`) continua aceitando só `assistant` e `human`: um conjunto só entra pela importação da etapa 2.

## Alternativas rejeitadas
- **Conjunto como entrada no catálogo de artigos:** misturaria licença de texto com licença de dado, e não teria hash de arquivo.
- **Registro sobrescrevível:** uma troca silenciosa de arquivo mudaria a origem de observações já gravadas.
- **Revisão linha a linha:** inviável com milhares de linhas. A revisão por mapeamento, com amostra de 20 linhas, foi a decisão 2 do responsável.

## Consequências
- **Invariante:** INV-73.
- **Inventário:** a migração é aditiva (tabela `dataset` e coluna `review_scope`). Os registros já gravados ficam com `review_scope` nulo.
- **Configuração:** nova variável `BIOGEN_DATASETS_DIR`, padrão `var/datasets`.
- **Etapa 2:** traz o mapeamento, `dataset check`, `dataset import` e `dataset fetch` com allowlist (INV-74 a INV-77).
- **Dados reais:** nenhum conjunto foi registrado. A primeira importação real depende de o responsável conferir uma licença.
