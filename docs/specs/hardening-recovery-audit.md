# Hardening, desempenho, recuperação e auditoria (Sprint 8)

Roadmap: "hardening, performance, recuperação e auditoria". Ameaças abertas que motivam a sprint: T09b (truncamento ou reescrita completa da trilha de auditoria, aberta desde a Sprint 0) e T03 (varredura de segredos parcial; gitleaks e Semgrep pendentes desde a Sprint 0). Decisão de desenho: [ADR-0017](../adr/0017-hmac-ancora-backup.md).

## Decisões do responsável (2026-12-17)
- Auditoria: **HMAC + âncora**, só biblioteca padrão.
- Recuperação: **backup verificável e restauração só em pasta nova** (nunca sobrescreve `var/`).
- CI: **gitleaks e Semgrep** no CI Linux, fixados por digest; nada instalado na máquina local.

## Critério de aceite (proposto; o roadmap não traz um)
1. **Auditoria (T09b → M).** Testes mostram que são detectados: (a) alteração de qualquer evento com MAC; (b) reescrita completa da cadeia sem a chave; (c) remoção de MACs a partir do ponto em que a chave foi criada; (d) corte do final da trilha, quando há âncora. A trilha real é verificada com a chave, e os eventos anteriores à chave aparecem contados como legados.
2. **Recuperação.** Backup das bases reais (`var/*.sqlite`, trilha de auditoria e `data/raw`) → verificação → restauração numa pasta nova. O instantâneo montado a partir da pasta restaurada tem o mesmo `snapshot_id` do original. Alteração de qualquer arquivo do backup, arquivo a mais e caminho com travessia no manifesto são detectados. A restauração recusa pasta não vazia.
3. **Desempenho.** Medida antes e depois, com o mesmo resultado bit a bit: a priorização real reproduz o relatório da Sprint 6. Montagem do instantâneo real pelo menos 2 vezes mais rápida, medida no mesmo processo alternando as versões. (A meta inicial era absoluta, abaixo de 3 s; foi trocada em 2026-12-17 porque o mesmo código levou de 2,8 s a 8,9 s nesta máquina no mesmo dia, e uma meta absoluta mediria a máquina, não o código.) API sob carga concorrente com p95 dentro do orçamento; clientes lentos não bloqueiam os demais; conexão ociosa é encerrada; acima do limite de conexões o servidor responde 503.
4. **Hardening no CI.** Jobs gitleaks e Semgrep fixados por digest, aprovados no GitHub. Gates do projeto aprovados.

## Auditoria: HMAC e âncora
- **Chave.** `var/audit.key` (configurável por `BIOGEN_AUDIT_KEY_PATH`), fora do Git, JSON `{"version": 1, "key": <64 hex>, "first_seq": N}`. Criada na primeira abertura da trilha com `secrets.token_hex(32)` e criação exclusiva (`O_EXCL`, modo 0600 onde o SO permitir). `first_seq` é o número de eventos já existentes: daí em diante todo evento precisa de MAC.
- **MAC por evento.** `mac = HMAC-SHA256(chave, hash)`, gravado ao lado de `hash`; não entra no cálculo do hash, então a cadeia SHA-256 continua verificável sem a chave.
- **Verificação.** Sem chave: só a cadeia (como antes). Com chave: cadeia + MAC válido em todo evento com `seq ≥ first_seq`; eventos anteriores contam como `legacy`. MAC ausente, inválido ou presente com formato errado → falha naquele evento.
- **Âncora.** `biogen audit anchor --out ARQ` grava `{"version": 1, "count", "last_hash", "mac", "created_at"}`, com `mac = HMAC(chave, "count:last_hash")`. `biogen audit verify --anchor ARQ` exige MAC da âncora válido, `count ≤ eventos` e `hash` do evento `count − 1` igual a `last_hash`. A âncora só protege contra corte do final se for guardada fora do alcance de quem altera a trilha (outra mídia ou outra máquina); isso é responsabilidade do operador.
- **Limite declarado.** Quem lê a chave na mesma máquina consegue forjar MACs. HMAC local eleva o custo e detecta alteração sem a chave; não substitui assinatura com chave fora da máquina (fora do escopo; exigiria dependência nova).

## Recuperação: backup e restauração
- `biogen backup create --out DIR` cria `DIR/backup-<UTC>/` (falha se já existir) com `stores/<nome>.sqlite` (API de backup do SQLite, leitura com `mode=ro`), `audit/audit.jsonl` (até a última linha completa), `raw/…` (cópia da camada bruta endereçada por conteúdo) e, por último, `manifest.json` (`version`, `created_at`, lista de arquivos com caminho relativo, bytes e SHA-256, e o último hash da trilha). **A chave de auditoria não entra no backup**: guarde-a à parte.
- `biogen backup verify DIR`: todo arquivo do manifesto existe com o SHA-256 declarado; nenhum arquivo fora do manifesto; `PRAGMA integrity_check = ok` em cada banco; cadeia da trilha válida.
- `biogen backup restore DIR --to NOVA`: verifica antes; `NOVA` não pode existir com conteúdo; caminhos do manifesto são relativos, sem `..`, sem unidade nem raiz. Produz `NOVA/var/*.sqlite`, `NOVA/var/audit.jsonl` e `NOVA/data/raw/…`, e informa as variáveis `BIOGEN_*_PATH` para usá-la. Nada em `var/` é tocado.
- Eventos de auditoria: `backup.created`, `backup.verified` e `backup.restored`, com caminho e SHA-256 do manifesto.

## Desempenho e hardening da API
- Priorização: vetores de critério pré-calculados uma vez; mesma ordem de soma, então os mesmos números em ponto flutuante (verificado contra o Markdown dourado e o relatório real).
- Servidor: limite de conexões simultâneas (`MAX_CONNECTIONS = 64`); acima dele, 503 `problem+json` sem processar a requisição. Tempo limite por conexão continua 10 s.
- Testes: carga com 8 clientes concorrentes; 40 conexões ociosas abertas enquanto um cliente legítimo é atendido; conexão ociosa encerrada após o tempo limite (reduzido no teste).

## CI
- Job `security` separado do `gates`: gitleaks (imagem oficial fixada por digest, histórico completo, `--redact`) e Semgrep (imagem oficial fixada por digest, regras públicas `p/python` e `p/secrets`, `--metrics=off`, `--error`). Falha bloqueia o job. Nenhum token ou serviço pago.

## Invariantes
- INV-48 ∀ evento e com seq(e) ≥ first_seq • mac(e) = HMAC(k, hash(e)); verify(trilha, k) = ok ⇒ nenhum evento desde first_seq alterado sem k
- INV-49 âncora(n, h) válida ⇒ |trilha| ≥ n ∧ hash(trilha[n − 1]) = h
- INV-50 verify(backup) = ok ⇒ ∀ arquivo f do manifesto • sha256(f) = declarado ∧ arquivos(backup) = manifesto ∪ {manifest.json}
- INV-51 restore(B, D) só escreve dentro de D, D vazio ou inexistente; snapshot_id(D) = snapshot_id(origem de B)
- INV-52 prioritize otimizado = prioritize anterior, bit a bit, para qualquer relatório e semente
- INV-53 conexões ativas ≤ MAX_CONNECTIONS; excedente recebe 503 sem tocar o instantâneo

## Ameaças
- T09b (atualizada): truncamento do final ou reescrita completa → HMAC + âncora.
- T35 (nova, TB3): backup adulterado ou manifesto com travessia de caminho usado na restauração; chave de auditoria vazada junto com o backup.
- T36 (nova, TB6): esgotamento de threads por conexões lentas ou ociosas.

## Fora do escopo
Assinatura assimétrica e chave fora da máquina; rotação de chave; backup criptografado ou remoto; restauração sobre `var/`; exposição da API fora do loopback.
