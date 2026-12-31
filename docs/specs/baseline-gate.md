# Especificação — gate de suficiência e decisão de baseline (Sprint 5)

Roadmap: "baseline preditivo somente se dados suficientes; aceite: validação independente ou decisão de não treinar". Requisito RF08. Critério de parada em [science.md](../science.md): sem genótipos vinculados a fenótipos comparáveis, não treinar modelo fictício. ADR-0014.

## Escopo
- Avaliar, sem rede e de forma determinística, se o inventário (Sprint 4) sustenta um baseline preditivo genótipo → fenótipo.
- Pré-registrar o protocolo (limites, validação, comparador, métricas) **antes** de existir qualquer dado elegível, para que os limites não sejam ajustados depois de ver resultados.
- Emitir um registro de decisão auditável (JSON + Markdown + evento de auditoria) com impressão digital SHA-256 das entradas.
- Listar as cultivares com genótipo a priorizar na curadoria fenotípica.
- Fora do escopo: o código de treino. Ele só é escrito, por ADR própria e com revisão, quando o gate abrir (YAGNI; evita modelo sem dado).

## Entradas
- `report`: saída de `build_report` (Sprint 4): para cada cultivar nomeada, `genotype`, `assemblies` e `runs`.
- `observations`: `Inventory.observations()`; só as com `verified = true` contam.
- `markers`: chaves de cultivar com matriz de marcadores local e versionada. **Hoje nenhuma fonte de marcadores está implementada**: o valor é sempre vazio. Metadado ENA indica que existe sequência, não que exista genótipo chamado; chamar variantes em cana poliploide exige baixar leituras e um pipeline revisado (fora do escopo e do orçamento local).

## Protocolo vigente: versão 4 (Sprint 13; ADR-0025)
A v4 está especificada em [baseline-gate-v4.md](baseline-gate-v4.md) e aprovada pelo responsável em 2026-12-29:
- alvos substitutos (produção de colmos e fibra) ao lado dos alvos de energia da v3;
- `target_tier` registrado na decisão;
- só grupo-alvo decide;
- elegível = genótipo ENA ou matriz de marcadores.

Os limites e as demais regras da v3 continuam valendo. A decisão segue **não treinar** ([reports/baseline-decision-v5.md](../reports/baseline-decision-v5.md); a v5, com o check `panel`, está em [marker-panel.md](marker-panel.md)). A v3 abaixo fica registrada como substituída.

## Protocolo versão 3 (Sprint 12; ADR-0024; substituída pela v4)
Motivo: esquema de observação v2 ([observation-schema-v2.md](observation-schema-v2.md)), que aplica as regras R-17 e R-18 deixadas pendentes na v2. Aprovado pelo responsável em 2026-12-28. Limites numéricos inalterados. A decisão segue **não treinar** ([reports/baseline-decision-v3.md](../reports/baseline-decision-v3.md)). A v2 abaixo fica registrada como substituída; nada nela foi editado.

| Mudança v2 → v3 | Regra v3 | Achado |
|---|---|---|
| grupo | (característica, unidade, base, **tecido**, **classe de método**); classes e tecidos diferentes nunca se somam | R-17 |
| alvos primários | biomassa (t/ha/yr, seca, `aboveground`) em `plot-harvest` ou `component-sum`; celulose (%, seca, `stalk`) em `two-stage-acid`, `detergent` ou `nir-prediction`: 5 grupos primários, listados sempre | R-17 |
| classes que nunca passam | `model-estimate`, `other` e `unclassified` (observação sem classe) aparecem no relatório com o check `method` reprovado | R-17 |
| fonte independente | publicações ligadas por um mesmo ensaio (local, ano e identificador, todos informados; espaços colapsados, sem distinção de caixa, ano inteiro) formam uma fonte só; a ligação é transitiva e vale entre grupos; sem os três campos, a publicação é a fonte. O check `publications` vira `sources`, com o mesmo piso (3) | R-18 |
| dobras e validação | dobra = fonte com ≥ 10 cultivares elegíveis exclusivas dela; validação leave-one-source-out | R-18 |

Monotonia (INV-35, v3): como na v2, e também uma observação nova que revele ensaio comum a duas publicações junta as duas numa fonte e pode fechar o gate. Isso é desejado (INV-70).

## Protocolo versão 2 (Sprint 6, pré-registrada antes de haver dado elegível; substituída pela v3)
Motivo: revisão científica da Sprint 6 (`docs/reports/scientific-review-sprint6.md`, R-11 a R-18). A decisão "não treinar" não muda (0 observações, 0 marcadores). A v1 abaixo fica registrada como substituída; nada nela foi editado.

| Mudança v1 → v2 | Regra v2 | Achado |
|---|---|---|
| vazamento por cultivar | validação leave-one-publication-out **agrupada por publicação e cultivar**: toda cultivar presente na publicação de teste sai do treino; dobra = publicação com ≥ `MIN_FOLD_CULTIVARS` cultivares elegíveis **exclusivas** dela no grupo; leave-one-cultivar-out só como análise secundária | R-11 |
| contexto do ensaio | campos obrigatórios por observação: `cycle` (planta, soca n), `age_months`, `irrigation`, `site`, `year`, `replicates`, `trial`; check `context` = ≥ 30 cultivares elegíveis com ao menos uma observação completa. O esquema de observação da Sprint 4 **não tinha** esses campos; desde a Sprint 10 eles existem (migração aditiva, INV-60), e só conta observação com os sete preenchidos. Campo que a fonte não informa fica nulo (nunca inventado) | R-12, R-18 |
| unidade de análise | cultivar × publicação × ambiente; média dentro da publicação, ponderada pelo n informado; nenhuma publicação domina o treino sem ponderação declarada | R-13 |
| Spearman por dobra | `MIN_FOLD_CULTIVARS` 5 → 10 (com n = 5 o ρ só assume passos de 0,1; com n = 10 o passo fica ≈ 0,012: justificativa combinatória); Spearman principal sobre as previsões agrupadas de todas as dobras | R-14 |
| marcadores | matriz aceita só com dosagem ou presença/ausência declarada, fração de ausentes e pipeline versionados, e registro de que a accession sequenciada é o mesmo clone fenotipado; os números serão fixados na especificação de marcadores antes de qualquer uso | R-15 |
| regra de vitória | RMSE menor que o da média do treino em ≥ 2/3 das dobras **e** Spearman agrupado com IC 95% por bootstrap acima de 0; reportar também o RMSE após centralizar pela média da publicação de teste (separa ambiente de genótipo). Limites de engenharia, sem calibração | R-16 |
| método de celulose | observações de `trait:cellulose` só se agrupam com o mesmo método analítico, de vocabulário controlado revisado por humano (a criar com a curadoria); até lá o campo `method` é registrado e conferido no treino | R-17 |
| independência por ensaio | o mesmo `trial` em várias publicações conta uma vez; aplicado quando o esquema v2 de observação existir (o check `context` já exige `trial`) | R-18 |
| pisos | 30 cultivares, 3 publicações, 2 dobras mantidos como pisos provisórios, sem calibração empírica; não ajustar depois de ver resultados | R-19 |

Monotonia (INV-35, v2): marcadores novos e cultivares novas no grupo nunca fecham um gate aberto. Nova observação de cultivar já presente pode revelar que ela não é exclusiva de uma publicação e fechar uma dobra: isso é desejado.

## Protocolo pré-registrado (versão 1 — substituída pela v2)
Limites provisórios: são decisões de engenharia conservadoras, **não** derivadas de literatura, e ficam sujeitos à revisão científica da Sprint 6. Mudar um limite exige nova versão do protocolo.

| Parâmetro | Valor | Motivo |
|---|---|---|
| `MIN_CULTIVARS` | 30 | cultivares com genótipo **e** fenótipo verificado no mesmo grupo; abaixo disso a variância da validação domina |
| `MIN_PUBLICATIONS` | 3 | fontes distintas no grupo; uma fonte só não separa genótipo de ambiente/método |
| `MIN_FOLD_CULTIVARS` | 5 | uma publicação só serve de dobra de validação com ≥ 5 cultivares elegíveis |
| `MIN_FOLDS` | 2 | ao menos 2 publicações-dobra: uma pode ficar de fora inteira (validação independente) |
| validação | leave-one-publication-out | a publicação é a unidade de independência (ambiente, método, laboratório) |
| comparador | média do treino | o modelo precisa vencer a média para valer algo |
| métricas | RMSE e Spearman | erro absoluto e ordenação (seleção de material) |
| alvos primários | `trait:biomass` (t/ha/yr, dry); `trait:cellulose` (%, dry) | unidade primária do protocolo científico |

Grupo = (característica, unidade, base). Nada é convertido nem agregado entre grupos: `%` e `g/kg` ficam separados e massa seca nunca se mistura com fresca.

## Regras (INV-33 a INV-36)
Para cada grupo g:
- elegíveis(g) = cultivares com `genotype = true` e ≥ 1 observação verificada em g.
- publicações(g) = publicações distintas das observações verificadas de elegíveis(g).
- dobras(g) = publicações com ≥ `MIN_FOLD_CULTIVARS` cultivares elegíveis.
- marcadas(g) = elegíveis(g) ∩ markers.
- g passa ⇔ |elegíveis| ≥ MIN_CULTIVARS ∧ |publicações| ≥ MIN_PUBLICATIONS ∧ |dobras| ≥ MIN_FOLDS ∧ |marcadas| ≥ MIN_CULTIVARS.
- `train` ⇔ algum grupo passa. Caso contrário, `outcome = "não treinar"` com as razões numéricas dos alvos primários.

Grupos listados: os dois alvos primários (sempre, mesmo vazios) e todo grupo com observação verificada, primários primeiro.

Prioridades de curadoria: cultivares com `genotype = true` e sem observação verificada, ordenadas por evidência de genótipo (montagens + corridas WGS/WXS/GBS/RAD-Seq GENOMIC) decrescente e depois pela chave; até 25, com marca Brasil (RB, SP, IAC, CTC) e número de títulos no catálogo.

## Invariantes
- INV-33 assess é determinístico e puro: mesma entrada ⇒ mesmo registro; `input_sha256` = SHA-256 do JSON canônico de (report, observations, markers ordenados); independente da ordem das observações.
- INV-34 train ⇒ ∃ g • g passa; observação não verificada nunca conta; base dry nunca agregada com fresh.
- INV-35 monotonia (v1): acrescentar observação verificada ou marcador nunca fecha um gate aberto; remover nunca abre. Na v2, ver a regra acima.
- INV-36 independência: repetir observações da mesma publicação não aumenta |publicações| nem |dobras|.
- INV-70 (v3) classes de método e tecidos diferentes nunca se somam; `other`, `model-estimate` e `unclassified` nunca passam; publicações do mesmo ensaio contam uma fonte.
- INV-71 (v4): `target_tier` acompanha toda decisão de treinar. Só os 12 grupos-alvo decidem, e um grupo substituto nunca é rotulado como alvo de energia. O relatório lista os 12 grupos, mesmo vazios.

## Saídas
- `reports/baseline-sprint5.json` (registro completo) e `docs/reports/baseline-decision-sprint5.md`; v2: `docs/reports/baseline-decision-v2.md`; v3: `docs/reports/baseline-decision-v3.md`; v4: `docs/reports/baseline-decision-v4.md`; v5 (vigente, padrão da CLI desde a Sprint 15): `reports/baseline-v5.json` e `docs/reports/baseline-decision-v5.md`.
- Evento de auditoria `baseline.assessed` com `input_sha256`, versão do protocolo, `train` e `outcome`.
- CLI `biogen baseline assess [--json-out] [--md-out]`, sem rede.

## Limitações
- Os limites são provisórios (ver acima). A decisão "não treinar" de hoje não depende deles: há 0 observações e 0 marcadores.
- Mesmo nome de cultivar não garante o mesmo material genético (Sprint 4, ressalvas).
- Fenótipo de literatura mistura ambientes e idades; a validação por publicação mede transferência entre estudos, não efeito genético causal.
