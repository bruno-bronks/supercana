# ADR-0017: HMAC local com âncora para a auditoria e backup verificável sem restauração destrutiva

Data: 2026-12-17. Status: aceito pelo responsável (escolhas de 2026-12-17). Especificação: [hardening-recovery-audit.md](../specs/hardening-recovery-audit.md).

## Contexto
A trilha `var/audit.jsonl` tem cadeia SHA-256 desde a Sprint 0, mas não detecta corte do final nem reescrita completa (T09b, aberta). As bases locais não têm cópia. O projeto só usa a biblioteca padrão em execução e não presume serviço pago nem remoto.

## Decisão
1. Cada evento novo recebe `mac = HMAC-SHA256(chave, hash)`. A chave fica em `var/audit.key` (fora do Git), criada uma vez com `secrets`, e registra `first_seq`: a partir dele todo evento precisa de MAC, o que impede remover MACs para fingir eventos legados.
2. Uma âncora exportável (`count`, `last_hash`, MAC) detecta corte do final quando guardada fora do alcance de quem altera a trilha.
3. Backup por cópia consistente do SQLite (API de backup), cópia da camada bruta e da trilha, manifesto SHA-256 escrito por último. Restauração só para pasta nova e vazia, depois de verificar o backup. A chave não entra no backup.

## Alternativas rejeitadas
- **Assinatura Ed25519**: verificação sem poder forjar, mas exige a dependência `cryptography` (não autorizada nesta sprint).
- **Só âncora, sem chave**: detecta corte, mas a reescrita do meio da cadeia passa se a âncora não existir.
- **Restaurar sobre `var/`**: operação destrutiva; o responsável preferiu restauração em pasta nova.

## Consequências
- Quem lê a chave na mesma máquina ainda forja MACs; o ganho é detectar alteração por quem não tem a chave e corte do final com âncora externa.
- A chave precisa de cópia própria; sem ela os MACs antigos não são verificáveis (a cadeia SHA-256 continua).
- Eventos anteriores à chave ficam como legados e são relatados como tal.
