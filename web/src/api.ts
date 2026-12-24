// Cliente da API `/v1`: só a mesma origem, sem credencial no JavaScript (INV-66, ADR-0022).

export type Health = { status: string; api_version: string };

export class ApiFailure extends Error {
  readonly status: number;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
  }
}

async function getJson(path: string, signal?: AbortSignal): Promise<unknown> {
  if (!path.startsWith("/v1/")) throw new Error("rota fora da API");
  const init: RequestInit = {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
    ...(signal ? { signal } : {}),
  };
  const resp = await fetch(path, init);
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // corpo não é JSON: mantém o status
    }
    throw new ApiFailure(resp.status, detail);
  }
  return resp.json();
}

export async function health(signal?: AbortSignal): Promise<Health> {
  const body = await getJson("/v1/health", signal);
  if (
    typeof body !== "object" ||
    body === null ||
    typeof (body as Health).status !== "string" ||
    typeof (body as Health).api_version !== "string"
  ) {
    throw new ApiFailure(0, "resposta inesperada de /v1/health");
  }
  return body as Health;
}
