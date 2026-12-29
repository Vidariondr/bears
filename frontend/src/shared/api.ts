const BASE_URL = '/api'

export type ModuleStatus = {
  module: string
  status: string
}

/** Whether AcoustID is off (no user key), on, or refusing a key, as the latest lookup found. */
export type AcoustidStatus = {
  state: 'off' | 'on' | 'user_key_refused' | 'app_key_refused'
  /** What the page shows, in plain words, written by the backend; null when AcoustID is on. */
  message: string | null
  /** How to fix it, naming the service and its setting: the message's tooltip. */
  detail: string | null
}

export class ApiError extends Error {
  status: number
  /** The `X-Error-Code` header, naming one kind of error among several with the same status. */
  code: string | null

  constructor(status: number, message: string, code: string | null = null) {
    super(message)
    this.status = status
    this.code = code
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  // Headers() accepts every HeadersInit shape (object, array of pairs, Headers); the caller's
  // Content-Type wins over the JSON default. A FormData body gets none, so the browser can set
  // multipart/form-data with its boundary.
  const headers = new Headers(init?.headers)
  if (!headers.has('Content-Type') && !(init?.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`${BASE_URL}${path}`, { ...init, headers })
  if (!response.ok) {
    const detail = await response.text()
    throw new ApiError(response.status, detail || `request failed: ${response.status}`, response.headers.get('X-Error-Code'))
  }
  if (response.status === 204) {
    return undefined as T
  }
  return response.json()
}

export async function getModuleStatus(apiPath: string): Promise<ModuleStatus> {
  return request<ModuleStatus>(`/${apiPath}/status`)
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>(path)
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
}

export function apiPut<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: 'PUT', body: JSON.stringify(body) })
}

export function apiPatch<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: 'PATCH', body: JSON.stringify(body) })
}

/** PUT a multipart form, e.g. a file upload. */
export function apiPutForm<T>(path: string, form: FormData): Promise<T> {
  return request<T>(path, { method: 'PUT', body: form })
}

export function apiDelete<T>(path: string): Promise<T> {
  return request<T>(path, { method: 'DELETE' })
}
