# Especificação — esquema de observação v2: método analítico e tecido (Sprint 12)

- **Estado:** aprovada pelo responsável em 2026-12-28 (vocabulário, gate v3 e classificação dos 87 registros, sem ajustes). Decisões: [ADR-0024](../adr/0024-esquema-observacao-v2.md).
- **Base:** revisão científica da Sprint 6 (R-17: celulose sem método analítico; R-18: publicação como unidade de independência), curadoria da Sprint 10 ([published-phenotype-curation.md](published-phenotype-curation.md)), gate v2 ([baseline-gate.md](baseline-gate.md)) e a decisão de 2026-12-27 de manter a glucana fora (ADR-0020).
- **Fora do escopo:** novos artigos, treino de modelo e mudança dos limites numéricos do gate (30 cultivares, 3 fontes).

## Problema
1. `method` é texto livre. Duas observações de celulose medidas por métodos diferentes (fracionamento ácido × detergentes × NIR) caem no mesmo grupo do gate, que as trata como comparáveis.
2. Não há tecido. Fibra do colmo e da folha não podem ser gravadas sem se misturar; por isso a folha de PMC6796448 ficou de fora.
3. O gate conta publicações como fontes independentes. Duas publicações sobre o mesmo ensaio de campo contam duas vezes.

## Campos novos (rascunho e inventário)
| Campo | Valores | Regra |
|---|---|---|
| `method_class` | ver vocabulário | obrigatório em rascunho v2; tem de ser compatível com `trait` |
| `tissue` | `aboveground` (parte aérea inteira), `stalk` (colmo), `leaf` (folha), `other` | obrigatório em rascunho v2 |

`method` continua obrigatório, como descrição literal do método (com referência ao protocolo quando houver).

### Vocabulário de método (v1, aprovado em 2026-12-28)
| Classe | Vale para | Significado |
|---|---|---|
| `plot-harvest` | biomassa | colheita e pesagem da parcela com teor de matéria seca medido |
| `component-sum` | biomassa | soma de componentes secos medidos (ex.: folha + fibra + sólidos solúveis) |
| `model-estimate` | biomassa | estimativa por fórmula, alometria ou modelo a partir de outras medidas |
| `two-stage-acid` | fibra, celulose, hemicelulose, lignina | fracionamento por hidrólise ácida em duas etapas (ex.: NREL TP-510-42618) |
| `detergent` | fibra, celulose, hemicelulose, lignina | método dos detergentes (Van Soest: FDN, FDA, LDA) |
| `nir-prediction` | fibra, celulose, hemicelulose, lignina | predição por espectroscopia no infravermelho próximo, calibrada |
| `other` | todas | método fora das classes acima; a descrição em `method` é obrigatória e o grupo nunca passa no gate |

Adicionar classe exige nova versão do vocabulário, com revisão humana.

**Vocabulário v2 (Sprint 13, aprovado em 2026-12-29; [ADR-0025](../adr/0025-vocabulario-metodo-v2-tch.md)):**
- entra a característica `trait:cane-yield`, a produção de colmos (TCH), em `t/ha`, só `fresh` e só `stalk` (INV-72);
- entram as classes `plot-weighing` (TCH), `press-method` e `direct-wash` (fibra);
- `model-estimate` e `other` passam a valer também para TCH;
- as classes da v1 acima não mudam.

Detalhes em [baseline-gate-v4.md](baseline-gate-v4.md).

## Compatibilidade com o que já existe
- Rascunhos v1 (sem os campos novos) continuam válidos para o `check`, mas **não podem ser gravados** depois da v2: a revisão exige `method_class` e `tissue`.
- `method_class` e `tissue` **não entram no hash de conteúdo** da observação: classificam a mesma medida, que continua identificada pelo trecho, local e valor. Assim os 87 registros mantêm o hash, e uma medida rascunhada de novo em v2 continua reconhecida como já gravada.
- Os 87 registros verificados ficam com os campos nulos até a classificação humana: um arquivo versionado `data/curation/classification-v2.jsonl` liga (publicação, texto exato de `method`) a (`method_class`, `tissue`), com revisor `humano`. O comando `biogen curation classify` aplica só a registros ainda nulos, audita `curation.classified` e nunca altera valor, trecho ou revisor da medida.
- Registro sem classificação vai para o grupo `unclassified`, que nunca passa no gate.

### Classificação dos 87 registros (confirmada pelo responsável em 2026-12-28)
| Publicação | Método (resumo do texto gravado) | `method_class` | `tissue` | Linhas |
|---|---|---|---|---|
| 10.1186/s12870-024-04885-0 (PMC10949791) | TDM por fórmula de Mohanraj et al. | `model-estimate` | `aboveground` | 40 |
| 10.1111/ppl.13221 (PMC8247395) | TDM = peso seco de folha + fibra + sólidos solúveis | `component-sum` | `aboveground` | 40 |
| 10.1186/s13068-019-1588-3 (PMC6796448) | fibra total = glucana + xilana + AIL + ASL (NREL) | `two-stage-acid` | `stalk` | 7 |

## Gate v3 (nova versão; a v2 fica registrada)
- Grupo = (característica, unidade, base, tecido, classe de método). Observações com métodos diferentes nunca se somam (R-17).
- Alvos primários: biomassa (t/ha/ano, seca, `aboveground`) e celulose (%, seca, `stalk`), em qualquer classe medida (`plot-harvest`, `component-sum`; `two-stage-acid`, `detergent`, `nir-prediction`). `model-estimate`, `other` e `unclassified` aparecem no relatório e nunca passam.
- Fonte independente (R-18): observações de publicações diferentes com o mesmo ensaio (local, ano e identificador do ensaio, todos informados e normalizados) contam como uma fonte só. Sem os três campos, a publicação é a fonte. O mínimo continua 3 fontes; as dobras juntam publicações do mesmo ensaio.
- Limites numéricos inalterados. Decisão esperada com os dados de hoje: **não treinar** (0/30 nos dois alvos).

## Invariantes
- **INV-67** — `method_class` pertence ao vocabulário e é compatível com `trait`; `tissue` pertence ao vocabulário. Rascunho que viole é inválido no `check`.
- **INV-68** — Gravar exige `method_class` e `tissue`; nenhum registro gravado depois da v2 fica sem eles.
- **INV-69** — A classificação de registros antigos só preenche campos nulos, só por entrada humana versionada, e não muda o hash de conteúdo nem valor, trecho ou revisor.
- **INV-70** — No gate v3, grupos com classes de método diferentes nunca se somam; `other`, `model-estimate` e `unclassified` nunca passam; ensaios repetidos entre publicações contam uma vez.

## Testes (TDD)
- Unidade e propriedade: compatibilidade classe × característica; hash invariante aos campos novos; normalização da chave de ensaio.
- Contrato: `check` e revisão (terminal e web) com e sem os campos; `curation classify` (só nulos, idempotente, auditado, recusa entrada sem revisor humano ou que não casa exatamente).
- Gate v3: grupos separados por método e tecido; deduplicação de ensaio; decisão dourada com os dados sintéticos.
- Mutação nos módulos alterados, como nas sprints anteriores.

## Entregas
Spec e ADR-0024; campos no rascunho, inventário (migração de colunas), revisão (cartão do terminal e da tela web) e exportação; `curation classify`; gate v3 com relatório `docs/reports/baseline-decision-v3.md`; documentação sincronizada.
