# Especificação formal (estilo Z, revisão Sprint 0 — não verificada por provador)
Substitui a v0.1 (lacunas L3/L4 em sprint-0/ANALYSIS.md). Cada invariante é verificado por testes de exemplo e de propriedade (Hypothesis); ver [specs/traceability.md](specs/traceability.md). Testes não são prova.

**Tipos:** EVIDENCE, EDGE, TOOL, ROLE, URL, DIM ::= steps | llm_calls | input_tokens | output_tokens | retries | cost_micro_usd; TIER ::= light < standard < advanced < frontier.

**Estado**
```
evidence : ID ⇸ EVIDENCE            edges : ID ⇸ EDGE
support  : dom edges → ℙ dom evidence
status   : dom edges → {proposed, quarantined, approved, rejected}
published ⊆ dom edges
spent, limit : DIM → ℕ
allowed  : ROLE → ℙ TOOL           executed : seq (ROLE × TOOL)
audit    : seq RECORD
```
**Invariantes**
- INV-01 ∀ e ∈ dom edges • support(e) ≠ ∅ ∧ support(e) ⊆ dom evidence
- INV-02 published ⊆ {e | status(e) = approved}
- INV-03 ∀ d ∈ DIM • spent(d) ≤ limit(d)
- INV-04 operação negada ⇒ estado′ = estado (sem efeitos parciais)
- INV-05 ∀ (r,t) ∈ ran executed • t ∈ allowed(r)
- INV-06 ∀ x ∈ ran evidence • sha256(x.excerpt) = x.sha256 ∧ evidence só cresce (ids existentes imutáveis)
- INV-07 origem(pedido) = external_content ⇒ pedido negado
- INV-08 ∀ i • audit(i).prev_hash = hash(audit(i−1)) ∧ audit(i).hash = sha256(canon(audit(i) \ hash)); audit só recebe anexos
- INV-09 URL de saída aceita ⇒ esquema https ∧ host ∈ allowlist ∧ porta ∈ {443} ∧ todo IP resolvido é global
- INV-10 nenhum valor sob chave sensível ou padrão de segredo conhecido aparece em audit ou log
- INV-11 config padrão ⇒ external_enabled = false ∧ limit(cost_micro_usd) = 0
- INV-12 cada DOI, PMID e id OpenAlex (inclusive aliases) identifica no máximo uma publicação; registro que ligaria duas publicações vai para a quarentena
- INV-13 raw(s, h) existe ⇒ sha256(conteúdo) = h; arquivos brutos nunca são sobrescritos
- INV-14 reingerir o mesmo bruto não altera publicações nem aliases (só anexa run e sighting)
- INV-15 conexão de saída ⇒ IP de destino ∈ IPs validados para o host (INV-09), sem nova resolução
- INV-16 registro inválido ⇒ quarentena com motivo; nunca entra em publication
- INV-17 ∀ e ∈ edges • subject(e), object(e) ∈ dom entities
- INV-18 version(e) = #history(e); history só recebe anexos
- INV-19 aresta MENTIONS ⇒ o padrão léxico do objeto casa com o excerto de alguma evidência de suporte
- INV-20 build é determinístico e independente da ordem do catálogo
- INV-21 load(save(g)) = g (exportação canônica igual); leitura revalida hashes, endpoints e versões
- INV-22 resultado de consulta ⇒ ≥ 1 evidência com SHA-256 conferido; entidade desconhecida ⇒ abstenção
- INV-R1 mais ambiguidade, risco ou contexto ⇒ tier não diminui
- INV-R2 tier ≤ teto configurado
- INV-R3 risco crítico ⇒ tier ≥ advanced, ou negação explícita (sem rebaixamento silencioso)
- INV-R4 route é determinística
- INV-R5 chamada externa ⇒ external_enabled ∧ Charge(custo estimado) bem-sucedido

**Sprint 3 (busca e GraphRAG)**
- INV-23 fts(q) ∈ ("tok" (OR "tok")*)? com tok ∈ [a-z0-9]{2,}; ∀ q • search(q) não levanta erro de sintaxe
- INV-24 search(C, q) = search(π(C), q) para toda permutação π do corpus; empates ordenados por id
- INV-25 ∀ r ∈ answer(q) • r ∈ C ∧ ∃ ev ∈ evidence(r) • sha256(excerpt(ev)) = hash(ev); nível(r) ≤ depth ≤ 3; |graph_list| ≤ graph_limit
- INV-26 get(key(x)) ∈ {⊥, answer(x)}; x ≠ x′ ⇒ key(x) ≠ key(x′) (a menos de colisão SHA-256); sha256(value) ≠ value_sha ⇒ get = ⊥; |cache| ≤ max_entries
- INV-27 answer(q) ⇒ chamadas_externas′ = chamadas_externas ∧ spent′ = spent

**Sprint 4 (inventário genômico e fenotípico)**
- INV-28 url(k) = https://www.ebi.ac.uk/ena/portal/api/search?… com k ∈ KINDS ∧ fields(k) ⊆ FIELDS(k) ∧ ∀ f ∈ fields(k) • f ∉ *_ftp ∪ *_aspera ∪ *_galaxy; put(raw) precede parse(raw)
- INV-29 ∀ r ∈ parse(k, b) • accession(r) ∈ L(regex_k) ∧ |campo| ≤ 500; |ok| + |quarentena| = |linhas|; upsert(parse(b)) ∘ upsert(parse(b)) = upsert(parse(b))
- INV-30 classe(x) ∈ {missing, composite, species, unresolved} ⇒ key(x) = ⊥; key(x) = key(y) ⇔ alnum(upper(nfkd(x))) = alnum(upper(nfkd(y))); variants(k) = {x | key(x) = k}
- INV-31 add(B) ⇒ ∀ o ∈ B • pub(o) ∈ catálogo ∧ trecho(o) ≠ ∅ ∧ trait(o) ∈ léxico ∧ unit(o) ∈ U(trait(o)) ∧ base(o) ∈ {dry, fresh}; ∃ o ∈ B inválida ⇒ observações′ = observações
- INV-32 report(I, C) = report(I, π(C)); par(c, t, u, b) ⇒ genótipo(c) ∧ ∃ o verificada • (trait, unit, base)(o) = (t, u, b); base dry nunca agregada com fresh

**Sprint 5 (gate de baseline)**
- INV-33 assess(R, O, M) = assess(R, π(O), M) para toda permutação π; input_sha256 = sha256(canon(R, sort(O), sort(M)))
- INV-34 train ⇒ ∃ g • |elig(g)| ≥ 30 ∧ |pub(g)| ≥ 3 ∧ |dobras(g)| ≥ 2 ∧ |elig(g) ∩ M| ≥ 30 ∧ |elig(g) ∩ ctx(g)| ≥ 30; elig(g) só com observação verificada e genótipo; dry nunca agregado com fresh
- INV-35 (v2) M ⊆ M′ ∧ O′ \ O só com cultivares ausentes do grupo ⇒ passa(g, O, M) ⇒ passa(g, O′, M′); dobra = publicação com ≥ 10 cultivares exclusivas; contexto de ensaio obrigatório
- INV-36 assess(R, O ⁀ O, M).groups = assess(R, O, M).groups (repetir fonte não cria independência)

**Sprint 6 (hipóteses e priorização)**
- INV-37 validate(H) ⇒ ∀ h ∈ H • ∀ r ∈ evidence(h) • r ∈ catálogo ∪ inventário; ∃ h inválida ⇒ registro rejeitado inteiro
- INV-38 class(h) = associação ⇒ |pubs(h)| ≥ 2; (documentado ∨ associação) ∧ pubs(h) ≠ ∅ ⇒ "só título" ∈ incerteza(h); validação experimental ⇒ status = accepted ∧ revisor = humano
- INV-39 status = accepted ⇒ revisor = humano; status = reviewed-ia ⇔ revisor = ia (para estes dois estados); proposed ⇒ revisor = none; enumerados comparados sem normalização
- INV-40 prioritize(R, s) = prioritize(π(R), s); 1 ≤ p5 ≤ p95 ≤ n; 1 ≤ média ≤ n; 0 ≤ P(top k) ≤ 1
- INV-41 x′ᵢ(c) ≥ xᵢ(c) ∧ demais fixos ⇒ posto_iguais(c, x′) ≤ posto_iguais(c, x)

**Sprint 7 (API, dashboard e exportação)**
- INV-42 ∀ req • method(req) ∉ {GET, HEAD} ⇒ status = 405; handle(S, req) não altera S; HEAD(req) = GET(req) sem corpo
- INV-43 route(req) ≠ /v1/health ∧ token(req) ≠ T ⇒ status = 401; serve(T, host) ⇒ |T| ≥ 32 ∧ loopback(host)
- INV-44 paths(OpenAPI) = ROUTES; status ∈ 2xx ⇒ body ⊨ schema(route, status); status ≥ 400 ⇒ body ⊨ Problem ∧ body.status = status
- INV-45 concat(páginas a partir do 1º cursor) = sorted(coleção), sem repetição, ∀ limit ∈ [1, 100]
- INV-46 html(S) não contém <script, recurso externo nem 'unsafe-'; ∀ texto t de S • escape(t) ⊆ html(S)
- INV-47 payload_sha256 = SHA-256(canônico(payload)); chaves(payload) = lista permitida; envelope(S, t) determinístico

**Sprint 8 (hardening, desempenho, recuperação e auditoria)**
- INV-48 ∀ evento e com seq(e) ≥ first_seq • mac(e) = HMAC(k, hash(e)); check(trilha, k) = ok ⇒ nenhum evento desde first_seq alterado ou sem MAC
- INV-49 âncora(n, h) válida ⇒ |trilha| ≥ n ∧ hash(trilha[n − 1]) = h
- INV-50 verify(B) = ok ⇒ ∀ f ∈ manifesto(B) • sha256(f) = declarado ∧ arquivos(B) = manifesto(B) ∪ {manifest.json} ∧ caminhos seguros
- INV-51 restore(B, D) escreve só dentro de D, D vazio ou inexistente, depois de verify(B) = ok; snapshot_id(D) = snapshot_id(origem de B)
- INV-52 ∀ x, w • Ranker(x)(w) = ranks_Sprint6(x, w)
- INV-53 conexões em atendimento ≤ MAX_CONNECTIONS; excedente recebe 503 sem chegar ao núcleo

**Sprint 9 (dados de parceiro)**
- INV-54 check(f) não altera base alguma; ∀ célula c de f • c não aparece em saída nem trilha, salvo os enumerados fixos de trait, unit e basis
- INV-55 status(check(f)) = valid ⇒ ∀ linha • cultivar nomeada ∧ valor finito ∧ unidade ∈ UNITS(trait) ∧ base ∈ {dry, fresh} ∧ CONTEXT_FIELDS preenchidos

**Sprint 10 (curadoria de fenótipos publicados)**
- INV-56 o ∈ observações curadas ⇒ status(check(rascunho(o))) = valid ∧ confirmada(o) por revisor humano em terminal interativo ∧ revisor(o) ≠ ∅ ∧ reviewed_at(o) gravado
- INV-57 ∀ t ∈ trechos(o) • normalize(t) ⊑ normalize(texto(fonte(o))) ∧ sha256(bruto(fonte(o))) = source_sha256(o) ∧ publicação(fonte(o)) = publicação(o) ∧ valor(o) ∈ números(excerpt(o)) ∧ cultivar(o) ∈ tokens(excerpt(o))
- INV-58 to_text(x) não expande entidades nem acessa recurso externo; to_text(x) = to_text(x)
- INV-59 guardado(p) ⇒ open_access(p) ∧ in_epmc(p) ∧ pmcid(p) ≠ ∅ ∧ licença(p) começa com `cc`; host(req) ∈ {www.ebi.ac.uk (/europepmc/webservices/rest/), api.openalex.org}
- INV-60 ∀ o v1 • content_sha256(o) = sha256(canônico(campos_v1(o))), igual ao da Sprint 4; o sem contexto completo não conta como "com contexto" no gate
- INV-61 header(o) ≠ null ⇒ header(o), excerpt(o) ∈ linhas(texto(fonte(o))) ∧ ∃! i • cultivar(o) ∈ tokens(célula_i(header(o))) ∧ valor(o) ∈ números(célula_i(excerpt(o))) ∧ header(o) é a última linha igual antes de excerpt(o), a ≤ 50 linhas, sem linha `Table…` entre elas; header(o) = null ⇒ content_sha256(o) = hash curado anterior à ADR-0020

**Operações**
- AddEdge(e,s): pré s ≠ ∅ ∧ s ⊆ dom evidence; pós edges′ = edges ⊕ {e}, support′(e) = s.
- Charge(u): pré ∀ d • spent(d)+u(d) ≤ limit(d); pós spent′ = spent + u. Senão: BudgetExceeded e INV-04.
- Publish(e): pré status(e) = approved; pós published′ = published ∪ {e}.
- Authorize(r,t,o): pré t ∈ allowed(r) ∧ o ≠ external_content; pós executed′ = executed ⁀ ⟨(r,t)⟩.
