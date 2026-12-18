export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: unknown,
  ) {
    super(message);
  }
}

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

type Query = Record<string, string | number | boolean | null | undefined>;

export function toQuery(q?: Query): string {
  if (!q) return "";
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) {
    if (v === undefined || v === null || v === "") continue;
    p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  onUnauthorized = fn;
}

async function parseError(res: Response): Promise<ApiError> {
  let code = "ERROR";
  let message = `Request failed (${res.status})`;
  let details: unknown;
  try {
    const body = await res.json();
    if (body?.error) {
      code = body.error.code ?? code;
      message = body.error.message ?? message;
      details = body.error.details;
    }
  } catch {
    /* non-JSON error body */
  }
  if (res.status === 429) message = message || "Too many requests. Please wait and try again.";
  return new ApiError(res.status, code, message, details);
}

export async function api<T>(
  method: "GET" | "POST" | "PATCH" | "PUT" | "DELETE",
  path: string,
  opts: { query?: Query; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/bff/${path.replace(/^\/+/, "")}${toQuery(opts.query)}`, {
      method,
      headers: opts.body === undefined ? undefined : { "Content-Type": "application/json" },
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
      signal: opts.signal,
      cache: "no-store",
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "NETWORK", "Could not reach the server. Check your connection.");
  }
  if (!res.ok) {
    const err = await parseError(res);
    if (res.status === 401 && err.code !== "INVALID_MFA_CODE") onUnauthorized?.();
    throw err;
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const get = <T,>(path: string, query?: Query, signal?: AbortSignal) => api<T>("GET", path, { query, signal });
export const post = <T,>(path: string, body?: unknown) => api<T>("POST", path, { body: body ?? {} });
export const patch = <T,>(path: string, body: unknown) => api<T>("PATCH", path, { body });
export const put = <T,>(path: string, body: unknown) => api<T>("PUT", path, { body });

/** Field-level messages from a 422 validation error: the backend sends [{field, issue}]. */
export function fieldErrors(err: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (err instanceof ApiError && Array.isArray(err.details)) {
    for (const d of err.details as Array<{ field?: string; issue?: string }>) {
      if (d.field) out[d.field] = d.issue ?? "Invalid value";
    }
  }
  return out;
}
export const del = <T,>(path: string) => api<T>("DELETE", path);
