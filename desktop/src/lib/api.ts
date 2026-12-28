export interface HealthResponse {
  status: string
  application: string
  mode: string
}

export interface DashboardResponse {
  projects: number
  diagnostics: number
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
