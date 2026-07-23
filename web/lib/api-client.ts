/**
 * Client HTTP fino para o backend FastAPI (Desktop/DRE, roda em localhost:8000).
 *
 * Decisao de arquitetura: o FastAPI e o dono de toda a logica de negocio e
 * dos dados (calculo de DRE, OAuth com o Mercado Livre, conciliacao com o
 * Mercado Pago, SQLite). O Next.js e so a camada visual — nao ha client de
 * marketplace nem acesso a banco aqui, so chamadas HTTP pros endpoints JSON
 * do backend. Ver ARCHITECTURE.md.
 */

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

export class ApiError extends Error {
  status?: number;
  offline: boolean;

  constructor(message: string, status?: number, offline = false) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.offline = offline;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      cache: "no-store",
      headers: { Accept: "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(
      `Não foi possível conectar ao backend em ${API_BASE_URL}. Confirme que o servidor FastAPI está rodando (venv\\Scripts\\python.exe -m uvicorn app.main:app --reload).`,
      undefined,
      true
    );
  }

  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail = body?.detail ?? JSON.stringify(body);
    } catch {
      detail = await res.text().catch(() => "");
    }
    throw new ApiError(
      `Erro ${res.status} ao consultar ${path}${detail ? ` — ${detail}` : ""}`,
      res.status
    );
  }

  return (await res.json()) as T;
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>(path, { method: "GET" });
}

export function apiPost<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function apiDelete<T>(path: string): Promise<T> {
  return request<T>(path, { method: "DELETE" });
}

export { API_BASE_URL };
