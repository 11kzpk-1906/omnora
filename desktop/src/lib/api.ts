export interface HealthResponse {
  status: string
  application: string
  mode: string
  version: string
  database_initialized: boolean
}

export interface RegisteredProject {
  id: number
  name: string
  path: string
  created_at: string
}

export interface Diagnostic {
  name: string
  status: string
  details: string
}

export interface DashboardResponse {
  version: string
  projects: number
  registered_projects: RegisteredProject[]
  database_initialized: boolean
  diagnostics: Diagnostic[]
  issues: number
  system_status: string
}

const API_BASE = '/api'

async function request<T>(endpoint: string): Promise<T> {
  const response = await fetch(`${API_BASE}${endpoint}`)

  if (!response.ok) {
    throw new Error(`API request failed: ${response.status}`)
  }

  return response.json() as Promise<T>
}

export const api = {
  health: () => request<HealthResponse>('/health'),
  dashboard: () => request<DashboardResponse>('/dashboard'),
}
