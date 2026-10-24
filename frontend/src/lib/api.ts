/**
 * API client — thin fetch wrapper over the configured base URL.
 *
 * The Vite dev server proxies /api → http://127.0.0.1:8000, so the
 * relative path works in development. Set VITE_API_BASE_URL only when
 * deploying to a different origin (never put secrets here).
 */
const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? ''

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json', ...init?.headers },
    ...init,
  })

  if (!response.ok) {
    const text = await response.text().catch(() => response.statusText)
    throw new ApiError(response.status, text)
  }

  return response.json() as Promise<T>
}

// ── Response types ───────────────────────────────────────────────────────────

export interface HealthResponse {
  status: string
  app: string
  version: string
  timestamp: string
}

// ── API methods ──────────────────────────────────────────────────────────────

export const api = {
  health: (): Promise<HealthResponse> => request<HealthResponse>('/api/v1/health'),
}
