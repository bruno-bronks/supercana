# Especificação — hipóteses, priorização sob incerteza e revisão científica (Sprint 6)

Roadmap: "otimização de hipóteses, incerteza e revisão científica" (sem aceite definido; o aceite abaixo foi proposto nesta sprint). Base: [science.md](../science.md) (classes documentado, associação, hipótese, validação experimental; registrar resultados negativos e conflitos), decisão da Sprint 5 (não treinar) e skills/INDEX.md (otimização genética só com dados suficientes). ADR-0015.

## Aceite proposto
1. Registro de hipóteses versionado, validado contra o catálogo e o inventário, com classe de evidência, fontes de incerteza e critério de refutação em cada entrada; ≥ 3 hipóteses reais.
2. Priorização reprodutível dos alvos de curadoria/parceria com incerteza explícita (análise de sensibilidade aos pesos), sem prever fenótipo.
3. Relatório de revisão científica dos artefatos das Sprints 4–6 com cada achado tratado (corrigido, ou adiado com motivo).

"Otimização" aqui é **escolher o que investigar primeiro** sob incerteza, não otimização genética nem predição: sem fenótipo e sem marcadores (Sprint 5), qualquer otimização de cruzamento seria fictícia.

## 1. Registro de hipóteses (`biogen.hypotheses`)
Arquivo JSONL versionado em `data/hypotheses/registry.jsonl`. Campos (todos obrigatórios, nenhum extra):

| Campo | Regra |
|---|---|
| `id` | `H-` + 3 dígitos, único |
| `statement` | texto não vazio, ≤ 2000 |
| `class` | `documentado`, `associação`, `hipótese` ou `validação experimental` |
| `evidence` | lista não vazia de referências: `pub:…` (existe no catálogo) ou `ena:<tipo>:<accession>` (existe no inventário) |
| `uncertainty` | lista não vazia do vocabulário abaixo |
| `refutation` | como a hipótese seria refutada; não vazio, ≤ 2000 |
| `status` | `proposed`, `reviewed-ia`, `accepted` ou `rejected` |
| `reviewer` | `none`, `ia` ou `humano` |
| `notes` | texto ≤ 2000 (pode ser vazio) |

Vocabulário de incerteza: `poliploidia`, `nome≠material`, `metadado≠genótipo`, `ambiente`, `base/unidade`, `só título`, `fonte única`, `amostra pequena`, `viés de seleção`.

Regras de classe e estado (INV-37 a INV-39):
- toda referência resolve (catálogo ou inventário); senão o registro inteiro é rejeitado (atômico).
- `documentado` exige evidência resolvível (título no catálogo ou metadado ENA: fato da fonte, sem interpretação; revisão R-24); `associação` exige ≥ 2 publicações distintas; `validação experimental` só com `status = accepted` e `reviewer = humano`.
- `accepted` exige `reviewer = humano`: revisão por IA chega no máximo a `reviewed-ia`. `proposed` exige `reviewer = none`.
- evidência de catálogo (`pub:`, só título) obriga a incerteza `só título` quando a classe é `documentado` ou `associação`.
- incerteza inclui `espécie conflitante` (revisão R-05/R-22).

## 2. Priorização sob incerteza (`biogen.prioritize`)
Candidatos: cultivares com genótipo (metadado) do relatório da Sprint 4. Critérios, normalizados em [0, 1] pelo máximo entre candidatos:
- `genomic` = log(1 + montagens + corridas WGS/WXS/GBS/RAD-Seq GENOMIC);
- `expression` = log(1 + corridas RNA-Seq/miRNA-Seq TRANSCRIPTOMIC);
- `brazil` = 1 se a chave é de programa brasileiro: RB, SP, IAC (inclui IACSP) ou CTC seguido de dígito (`brazil_program`, critério único no projeto; revisão R-27);
- `literature` = 1 se há título no catálogo que cita o código.

Critérios constantes entre as candidatas ficam inativos: saem da amostragem e são informados (R-28). Escore = Σ wᵢ·xᵢ sobre os ativos. Os pesos são incertos: N = 2000 vetores ~ Dirichlet(1, …, 1) sobre os critérios ativos, com semente fixa. O relatório traz a correlação de Spearman entre `genomic` e `expression` (os dois medem esforço de sequenciamento; R-29). Para cada cultivar: posto com pesos iguais, posto médio, intervalo de postos 5–95%, e P(top 10). Saída ordenada por P(top 10) e depois posto médio; até 25 linhas.

Invariantes (INV-40, INV-41):
- determinística para a mesma semente e entrada; independente da ordem dos candidatos (empate pela chave).
- 1 ≤ p5 ≤ p95 ≤ n; 1 ≤ posto médio ≤ n; 0 ≤ P(top 10) ≤ 1. (A média pode sair do intervalo 5–95% quando a distribuição é assimétrica: 95% no posto 1 e 5% no 2 dão média 1,05 e p95 = 1.)
- monotonia: aumentar um critério de uma cultivar (demais fixos) nunca piora o posto dela sob pesos iguais.

Não é previsão de biomassa: ordena **onde a informação nova tem mais chance de gerar pares genótipo × fenótipo**. Os pesos não têm calibração empírica; por isso a saída é a distribuição de postos, não um posto único.

## 3. Revisão científica
Revisor: agente `scientific-validator` (tier frontier), **revisão por IA, não substitui especialista humano**. Escopo: regra de genótipo e classes de cultivar (Sprint 4), protocolo do gate (Sprint 5), registro de hipóteses e critérios de priorização (Sprint 6), léxico (T21). O revisor não tem rede: qualquer afirmação de literatura sem fonte no catálogo é marcada "não verificada". Saída: `docs/reports/scientific-review-sprint6.md`, tabela achado → severidade → tratamento. Achados que mudem o protocolo do gate geram nova versão (v2), nunca edição silenciosa da v1.

## Saídas
- CLI `biogen hypotheses check [--file]` (valida e resume; exit 2 se inválido).
- CLI `biogen prioritize [--json-out] [--md-out]` → `reports/priorities-sprint6.json` e `docs/reports/priorities-sprint6.md`.
- Evento de auditoria `prioritize.completed` com SHA-256 das entradas e semente.

## Limitações
- Pesos e critérios são escolhas de engenharia; a distribuição de postos mostra a sensibilidade a elas, não a correção delas.
- Volume de dados depositados reflete esforço de sequenciamento e interesse de grupos de pesquisa (viés de seleção), não mérito agronômico.
- A revisão por IA pode errar; aceitar uma hipótese é decisão humana.
