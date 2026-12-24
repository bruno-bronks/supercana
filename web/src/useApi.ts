import { useEffect, useState } from "react";

export type Load<T> =
  | { kind: "loading" }
  | { kind: "ok"; data: T }
  | { kind: "error"; status: number; message: string };

/** Busca dados a cada mudança de `key`; cancela a anterior. `fetcher` nulo = nada a buscar. */
export function useApi<T>(key: string, fetcher: ((signal: AbortSignal) => Promise<T>) | null): Load<T> | null {
  const [state, setState] = useState<Load<T> | null>(null);
  useEffect(() => {
    if (!fetcher) {
      setState(null);
      return undefined;
    }
    const ctrl = new AbortController();
    setState({ kind: "loading" });
    fetcher(ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted) setState({ kind: "ok", data });
      })
      .catch((err: unknown) => {
        if (ctrl.signal.aborted) return;
        const status = typeof err === "object" && err !== null && "status" in err ? Number(err.status) : 0;
        setState({ kind: "error", status, message: err instanceof Error ? err.message : "erro" });
      });
    return () => ctrl.abort();
    // `key` resume os parâmetros de `fetcher`; trocar `fetcher` sem trocar `key` não rebusca
  }, [key]);
  return state;
}
