export interface HealthResponse {
  status: string
  application: string
  mode: string
  version: string
  database_initialized: boolean
}
export interface RegisteredProject { id: number; name: string; path: string; created_at: string }
export interface Diagnostic { name: string; status: string; details: string }
export interface DashboardResponse {
  version: string
  projects: number
  registered_projects: RegisteredProject[]
  database_initialized: boolean
  diagnostics: Diagnostic[]
  issues: number
  system_status: string
}
export interface InitializeResponse {
  database_initialized: boolean
  schema_version: number
}
export interface InspectionResponse {
  root: string
  files_analyzed: number
  lines_total: number
  blank_lines: number
  todo_markers: number
  files_skipped: number
  extension_counts: Record<string, number>
}

declare global {
  interface Window {
    __TAURI__?: {
      core?: {
        invoke<T>(
          command: string,
          args?: Record<string, unknown>,
        ): Promise<T>
      }
    }
  }
}
const API_BASE = '/api'

async function responseError(response: Response): Promise<string> {
  let message = `Request failed: ${response.status}`
  try {
    const payload: unknown = await response.json()
    if (
      typeof payload === 'object' &&
      payload !== null &&
      'detail' in payload &&
      typeof payload.detail === 'string'
    ) {
      message = payload.detail
    }
  } catch {
    // Keep the status-based message.
  }
  return message
}

async function request<T>(
  endpoint: string,
  method: string,
  params: Record<string, unknown>,
  init?: RequestInit,
): Promise<T> {
  const invoke = window.__TAURI__?.core?.invoke
  if (invoke) {
    try {
      return await invoke<T>('omnora_bridge_call', { method, params })
    } catch (error) {
      throw new Error(
        typeof error === 'string' && error.trim()
          ? error
          : 'The local OMNORA request failed.',
        { cause: error },
      )
    }
  }
  const response = await fetch(`${API_BASE}${endpoint}`, init)
  if (!response.ok) throw new Error(await responseError(response))
  return response.json() as Promise<T>
}

function jsonPost(body: unknown): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }
}

export const api = {
  health: () => request<HealthResponse>('/health', 'health', {}),
  dashboard: () => request<DashboardResponse>('/dashboard', 'dashboard', {}),
  initializeStorage: () =>
    request<InitializeResponse>('/initialize', 'initialize_storage', {}, {
      method: 'POST',
    }),
  inspectProject: (path: string) =>
    request<InspectionResponse>(
      '/inspect',
      'inspect_project',
      { path },
      jsonPost({ path }),
    ),
}
