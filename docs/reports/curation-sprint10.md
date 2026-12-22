# Registro de curadoria — Sprint 10 (2026-12-21)

Fluxo: [specs/published-phenotype-curation.md](../specs/published-phenotype-curation.md); ADR-0019. Escopo: biomassa e composição (fibra, celulose, hemicelulose, lignina). Nenhum número deste registro foi importado: o inventário tem **0 observações** até o responsável rodar `biogen curation review`.

## Fontes coletadas (Europe PMC, acesso aberto, licença `cc*`)
Textos completos guardados na camada bruta local (`data/raw/europepmc/`, fora do Git) e registrados no inventário. Hash do bruto pelos 12 primeiros caracteres.

| DOI | PMCID | Licença | Bruto | Decisão |
|---|---|---|---|---|
| 10.1186/s12870-024-04885-0 | PMC10949791 | cc by | bc12f1ff9cbe | Rascunhado: 80 linhas (40 de biomassa seca, 40 de fibra) |
| 10.1016/j.vas.2026.100925 | PMC13756600 | cc by-nc | 50c598abf697 | Nada rascunhado: lignina expressa em relação à FDN, não à matéria seca; brix e pol são sacarose, fora do escopo |
| 10.1038/s41598-018-38316-6 | PMC6370852 | cc by | bbe572810e8e | Nada rascunhado: só resumos de população, em g por touceira |
| 10.3390/plants14050654 | PMC11901777 | cc by | dfe8f7b90ebf | Nada rascunhado: valores só em figura, em kg por amostra |
| 10.3390/plants14243717 | PMC12736929 | cc by | 0f372c6f2033 | Nada rascunhado: valores só em figuras |

Valor lido de figura não entra: o `check` exige que o número esteja escrito no trecho literal.

## Rascunhos (fora do Git, em `var/curation/drafts/`)
| Arquivo | Linhas | `check` | SHA-256 (12) |
|---|---|---|---|
| PMC10949791-biomassa.jsonl | 40 | valid, 0 problemas | 72830b86163e |
| PMC10949791-fibra.jsonl | 40 | valid, 0 problemas | c2db4360d157 |

- **Biomassa:** `trait:biomass`, t/ha, base `dry`, da Tabela 3 (colunas TDM (t/ha) de planta e de soca), 20 materiais × 2 ciclos.
- **Fibra:** `trait:fiber`, %, base `fresh`, das colunas Fibre (%) da mesma tabela. A base é fresca porque o denominador é o peso fresco da cana.
- **Contexto:** `cycle` 1 (planta) ou 2 (soca), idade 10 meses, irrigação `partial` (sequeiro com três irrigações de salvamento), local "Karnal, Haryana, India", 3 repetições, ensaio "ICAR-SBI Karnal energy cane trial"; `context_excerpt` com 5 trechos literais. `year` fica nulo porque o artigo não deixa claro o ano da colheita.
- Conferência manual por amostragem: três linhas da tabela (linhas 87, 93 e 106 do texto normalizado) bateram com o rascunho.

## Pontos para o revisor
- As médias do texto não batem com a Tabela 3. O texto dá 38,20 e 43,63 para o tipo I; a tabela dá 38,20 e 42,64 para o tipo I e 43,63 e 49,58 para o tipo II. O rascunho usa só os valores por material da tabela.
- SBIEC 13008, soca: TDM 18,77 t/ha com TDM 30,18%. Conferir na tabela antes de confirmar.
- O ano da colheita é ambíguo no artigo; ficou nulo.

## Revisão humana (2026-12-22)
O responsável revisou o rascunho de biomassa com `biogen curation review` (revisor `BB`) e confirmou as 40 linhas; o inventário passou a ter 40 observações verificadas (`trait:biomass`, t/ha, base seca; 20 cultivares × planta e soca). O rascunho de fibra não foi gravado.

`biogen baseline assess` (entradas `8283418002c1…`): decisão **não treinar**. As 40 linhas formam o grupo `trait:biomass (t/ha, dry)`, que não é alvo do protocolo v2 (o alvo é t/ha/ano; converter exigiria dividir pela idade, e a curadoria só aceita números escritos); 0 elegíveis, porque nenhuma das 20 cultivares tem genótipo; 0 com contexto completo, porque o ano é nulo.

## Efeito no gate de baseline
Dos 20 materiais do artigo, só CO0238 e COS767 aparecem no inventário ENA, e só como metadado de amostra, sem genótipo. Confirmar essas 80 linhas não abre o gate v2 (≥ 30 cultivares com genótipo, fenótipo, contexto e marcadores em ≥ 3 publicações). O valor desta curadoria é exercitar o fluxo e começar a base fenotípica com fonte.

## Como revisar
Num terminal interativo, com um pseudônimo ou iniciais como revisor (fica gravado localmente):

```text
uv run --frozen --no-sync biogen curation review var/curation/drafts/PMC10949791-biomassa.jsonl --reviewer <ID>
uv run --frozen --no-sync biogen curation review var/curation/drafts/PMC10949791-fibra.jsonl --reviewer <ID>
```

Depois: `biogen baseline assess` e `biogen inventory report`.
