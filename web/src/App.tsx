import { useEffect, useState } from "react";
import { health, type Health } from "./api";

type State =
  | { kind: "loading" }
  | { kind: "ok"; health: Health }
  | { kind: "error"; message: string };

export function App() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const ctrl = new AbortController();
    health(ctrl.signal)
      .then((h) => setState({ kind: "ok", health: h }))
      .catch((err: unknown) => {
        if (ctrl.signal.aborted) return;
        setState({ kind: "error", message: err instanceof Error ? err.message : "erro" });
      });
    return () => ctrl.abort();
  }, []);

  return (
    <main>
      <h1>Bronk's BioGen AI — SuperCana</h1>
      <section aria-labelledby="estado-api">
        <h2 id="estado-api">Estado da API</h2>
        {state.kind === "loading" && <p role="status">Consultando a API…</p>}
        {state.kind === "ok" && (
          <p role="status">
            API {state.health.status}, versão {state.health.api_version}
          </p>
        )}
        {state.kind === "error" && <p role="alert">API indisponível: {state.message}</p>}
      </section>
    </main>
  );
}
