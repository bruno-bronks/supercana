import type { ReactNode } from "react";
import type { Load } from "./useApi";

/** Estado de carregamento ou erro sempre visível; nunca preenche com exemplo. */
export function Status<T>({ load, children }: { load: Load<T> | null; children: (data: T) => ReactNode }) {
  if (load === null) return null;
  if (load.kind === "loading") return <p role="status">Carregando…</p>;
  if (load.kind === "error") {
    return (
      <div role="alert" className="erro">
        <p>Erro da API: {load.message}</p>
        {load.status === 401 && (
          <p>
            A API exige autenticação: faça o login pelo navegador (<a href="/auth/login">Entrar</a>,
            se o servidor tiver login configurado) ou use um cliente com o token.
          </p>
        )}
      </div>
    );
  }
  return <>{children(load.data)}</>;
}
