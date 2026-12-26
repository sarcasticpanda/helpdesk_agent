// The portal's JSON calls (app/routes/portal_api.py). Errors come back in the page language; a network failure
// or an unexpected answer becomes a plain message here, so every caller shows something useful.

export type ApiResult<T> =
  | { ok: true; status: number; data: T }
  | { ok: false; status: number; error: string; field: string | null }

interface Options {
  method?: "GET" | "POST"
  body?: unknown
  lang: string
  fallbackError: string
  networkError: string
  timeoutMs?: number
}

export async function api<T>(path: string, options: Options): Promise<ApiResult<T>> {
  const url = `${path}${path.includes("?") ? "&" : "?"}lang=${encodeURIComponent(options.lang)}`
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), options.timeoutMs ?? 20_000)
  let response: Response
  try {
    response = await fetch(url, {
      method: options.method ?? "GET",
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json", ...(options.body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal,
    })
  } catch {
    return { ok: false, status: 0, error: options.networkError, field: null }
  } finally {
    window.clearTimeout(timer)
  }
  let payload: unknown = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }
  if (response.ok && payload && typeof payload === "object") {
    return { ok: true, status: response.status, data: payload as T }
  }
  const problem = (payload ?? {}) as { error?: unknown; field?: unknown }
  return {
    ok: false,
    status: response.status,
    error: typeof problem.error === "string" && problem.error ? problem.error : options.fallbackError,
    field: typeof problem.field === "string" ? problem.field : null,
  }
}
