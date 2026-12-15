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

## Protocolo pré-registrado (versão 1)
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
- INV-35 monotonia: acrescentar observação verificada ou marcador nunca fecha um gate aberto; remover nunca abre.
- INV-36 independência: repetir observações da mesma publicação não aumenta |publicações| nem |dobras|.

## Saídas
- `reports/baseline-sprint5.json` (registro completo) e `docs/reports/baseline-decision-sprint5.md`.
- Evento de auditoria `baseline.assessed` com `input_sha256`, versão do protocolo, `train` e `outcome`.
- CLI `biogen baseline assess [--json-out] [--md-out]`, sem rede.

## Limitações
- Os limites são provisórios (ver acima). A decisão "não treinar" de hoje não depende deles: há 0 observações e 0 marcadores.
- Mesmo nome de cultivar não garante o mesmo material genético (Sprint 4, ressalvas).
- Fenótipo de literatura mistura ambientes e idades; a validação por publicação mede transferência entre estudos, não efeito genético causal.
