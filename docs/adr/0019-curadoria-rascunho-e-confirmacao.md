# ADR-0019: curadoria com rascunho do assistente e confirmação humana

Data: 2026-12-21. Status: aceito pelo responsável (escolhas de 2026-12-21). Especificação: [published-phenotype-curation.md](../specs/published-phenotype-curation.md).

## Contexto
O inventário tem 0 observações fenotípicas. A regra da Sprint 4 (T29) proibia o assistente de criar observações, porque a veracidade do trecho exige revisão humana. Ler artigos e copiar tabelas só à mão é lento, e o gate também exige contexto de ensaio, que o inventário não guardava.

## Decisão
1. O assistente pode **rascunhar** observações, mas só a partir de texto completo de acesso aberto guardado na camada bruta. O rascunho não é observação.
2. Um verificador sem rede confere que os trechos são literais no texto guardado, que valor e cultivar aparecem no trecho e que os campos seguem o modelo.
3. Só a confirmação humana, linha a linha, em terminal interativo, importa a observação, com revisor e data.
4. Fonte de texto: Europe PMC (EMBL-EBI), só artigos com acesso aberto e licença `cc*`; catálogo pela OpenAlex por DOI.
5. O inventário ganha colunas opcionais de contexto e procedência; as observações v1 mantêm seu hash.

## Alternativas rejeitadas
- **Só curadoria humana**: mantém T29 sem resíduo, mas é a mais lenta; continua possível pelo `biogen inventory observe`.
- **Assistente importa direto**: sem confirmação humana, alucinação viraria dado.
- **PDF com OCR**: dependência nova e trechos não verificáveis com exatidão.
- **Rejeitar todo `DOCTYPE`**: os artigos JATS reais trazem `DOCTYPE` com DTD externa; basta recusar entidades e subconjunto interno.

## Consequências
- T29 continua coberta, agora por verificação de máquina e confirmação humana; T38, T39 e T40 são novas.
- A confirmação por terminal é controle de processo: um agente com pseudo-terminal poderia contorná-la.
- Os textos completos ficam em `var/` (fora do Git); a licença de cada um é gravada.
