// Revisão de curadoria pelo navegador (Sprint 11, etapa 4b; INV-62, INV-63, INV-64).
// Nenhuma decisão vem marcada; o lote só é gravado com todas decididas, sessão válida, CSRF e
// passkey recente (step-up). Antes de ir confirmar a passkey, as decisões ficam no sessionStorage
// e só voltam se o SHA-256 do lote for o mesmo. Quem grava e audita é o servidor.

import { useState } from "react";
import * as api from "./api";
import { Status } from "./Status";
import { useApi } from "./useApi";

export const STORAGE_PREFIX = "biogen.curadoria.";
const LABEL: Record<api.Decision, string> = { confirmed: "confirmar", rejected: "rejeitar", skipped: "pular" };
type Navigate = (url: string) => void;
type Choice = api.Decision | null;
type ValidDraft = Extract<api.Draft, { status: "valid" }>;

function restore(d: ValidDraft): Choice[] {
  const empty = d.pending.map((): Choice => null);
  try {
    const saved: unknown = JSON.parse(sessionStorage.getItem(STORAGE_PREFIX + d.name) ?? "null");
    if (typeof saved !== "object" || saved === null) return empty;
    const { sha, decisions } = saved as { sha?: unknown; decisions?: unknown };
    if (sha !== d.draft_sha256 || !Array.isArray(decisions) || decisions.length !== d.pending.length) return empty;
    if (!decisions.every((x) => (api.DECISIONS as readonly unknown[]).includes(x))) return empty;
    return decisions as api.Decision[];
  } catch {
    return empty;
  }
}

function LoginPrompt() {
  return (
    <p>
      A revisão exige login. <a href="/auth/login">Entrar</a>
    </p>
  );
}

export function Curadoria({ navigate = (u) => window.location.assign(u) }: { navigate?: Navigate }) {
  const [out, setOut] = useState(false);
  const load = useApi(out ? "session:out" : "session", out ? null : api.session);
  return (
    <section aria-labelledby="t-curadoria">
      <h2 id="t-curadoria">Curadoria</h2>
      {out || (load?.kind === "error" && load.status === 401) ? (
        <LoginPrompt />
      ) : (
        <Status load={load}>{(s) => <Painel session={s} navigate={navigate} onLogout={() => setOut(true)} />}</Status>
      )}
    </section>
  );
}

function Painel({ session, navigate, onLogout }: { session: api.Session; navigate: Navigate; onLogout: () => void }) {
  const load = useApi("drafts", api.drafts);
  const [error, setError] = useState("");
  const sair = () => {
    api.logout(session.csrf).then(onLogout, (e: unknown) => setError(e instanceof Error ? e.message : "erro"));
  };
  return (
    <>
      <p>
        Sessão de <strong>{session.sub}</strong>.{" "}
        {session.review_allowed && session.review_until !== null
          ? `Passkey confirmada; vale para um lote até ${new Date(session.review_until * 1000).toLocaleTimeString("pt-BR")}.`
          : "Gravar um lote exige confirmar a passkey antes."}{" "}
        <button type="button" onClick={sair}>
          Sair
        </button>
      </p>
      {error && (
        <p role="alert" className="erro">
          Erro da API: {error}
        </p>
      )}
      <Status load={load}>
        {(drafts) =>
          drafts.length === 0 ? (
            <p>Nenhum rascunho no diretório de curadoria do servidor.</p>
          ) : (
            drafts.map((d) =>
              d.status === "valid" ? (
                <Lote key={d.name} draft={d} session={session} navigate={navigate} />
              ) : (
                <p key={d.name}>
                  {d.status === "invalid"
                    ? `${d.name}: inválido, ${d.problems} problemas — corrija pelo terminal (biogen curation validate).`
                    : `${d.name}: ilegível (tamanho, tipo ou permissão).`}
                </p>
              ),
            )
          )
        }
      </Status>
    </>
  );
}

function Medida({ card, index, name, value, onChange }: {
  card: api.Card;
  index: number;
  name: string;
  value: Choice;
  onChange: (d: api.Decision) => void;
}) {
  const ctx = Object.entries(card.context);
  const ctxEx = Object.entries(card.context_excerpts);
  return (
    <li className="medida">
      <p>
        <strong>
          {card.cultivar} · {card.trait} = {String(card.value)} {card.unit} ({card.basis})
        </strong>
      </p>
      <p>
        {card.title ?? card.publication} — {card.locator}. Método: {card.method}. Rascunho de {card.drafted_by}.
      </p>
      {ctx.length > 0 && <p>Contexto: {ctx.map(([k, v]) => `${k}=${String(v)}`).join("; ")}</p>}
      <blockquote>{card.excerpt}</blockquote>
      <p>Trecho da unidade: {card.unit_excerpt}</p>
      {card.header_excerpt && <p>Cabeçalho: {card.header_excerpt}</p>}
      <p>
        Classe do método: {card.method_class ?? "—"} · tecido: {card.tissue ?? "—"}
      </p>
      {ctxEx.map(([k, v]) => (
        <p key={k}>
          Trecho de {k}: {v}
        </p>
      ))}
      <div role="radiogroup" aria-label={`Decisão para a medida ${index + 1}`}>
        {api.DECISIONS.map((d) => (
          <label key={d}>
            <input type="radio" name={name} value={d} checked={value === d} onChange={() => onChange(d)} />
            {LABEL[d]}
          </label>
        ))}
      </div>
    </li>
  );
}

function Lote({ draft, session, navigate }: { draft: ValidDraft; session: api.Session; navigate: Navigate }) {
  const [choices, setChoices] = useState<Choice[]>(() => restore(draft));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState<api.ReviewSummary | null>(null);
  const complete = choices.every((c) => c !== null);
  const decisions = choices.filter((c): c is api.Decision => c !== null);

  const stepup = () => {
    sessionStorage.setItem(STORAGE_PREFIX + draft.name, JSON.stringify({ sha: draft.draft_sha256, decisions }));
    navigate("/auth/stepup");
  };
  const gravar = () => {
    setBusy(true);
    setError("");
    api
      .review(session.csrf, { draft: draft.name, draft_sha256: draft.draft_sha256, decisions })
      .then((s) => {
        sessionStorage.removeItem(STORAGE_PREFIX + draft.name);
        setDone(s);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "erro"))
      .finally(() => setBusy(false));
  };

  return (
    <article aria-label={`Lote ${draft.name}`}>
      <h3>
        {draft.name} — {draft.rows} linhas, {draft.already_recorded} já gravadas, {draft.pending.length} pendentes
      </h3>
      <p className="sha">SHA-256 {draft.draft_sha256}</p>
      {done ? (
        <p role="status">
          Lote gravado: confirmadas {done.confirmed}, rejeitadas {done.rejected}, puladas {done.skipped}; inseridas:{" "}
          {done.inserted}. Para outro lote, confirme a passkey de novo.
        </p>
      ) : draft.pending.length === 0 ? (
        <p>Nada pendente neste lote.</p>
      ) : (
        <>
          <ol>
            {draft.pending.map((card, i) => (
              <Medida
                // a ordem das pendências é a do arquivo, fixada pelo SHA
                key={i}
                card={card}
                index={i}
                name={`${draft.name}#${i}`}
                value={choices[i] ?? null}
                onChange={(d) => setChoices((cs) => cs.map((c, j) => (j === i ? d : c)))}
              />
            ))}
          </ol>
          {error && (
            <p role="alert" className="erro">
              Erro da API: {error}
            </p>
          )}
          {session.review_allowed ? (
            <button type="button" disabled={!complete || busy} onClick={gravar}>
              Gravar lote ({decisions.length}/{draft.pending.length} decididas)
            </button>
          ) : (
            <button type="button" disabled={!complete} onClick={stepup}>
              Confirmar com a passkey e gravar ({decisions.length}/{draft.pending.length} decididas)
            </button>
          )}
        </>
      )}
    </article>
  );
}
