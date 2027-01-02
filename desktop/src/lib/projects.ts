import type { RegisteredProject } from './api'

export interface RegisterProjectInput {
  path: string
  name?: string
}

/**
 * Register a project through the local Python backend.
 * In the native desktop shell this uses the managed Tauri sidecar bridge;
 * in browser development it falls back to the local FastAPI endpoint.
 */
export async function registerProject(
  input: RegisterProjectInput,
): Promise<RegisteredProject> {
  const invoke = window.__TAURI__?.core?.invoke
  if (invoke) {
    const name = input.name?.trim()
    const params = name ? { path: input.path, name } : { path: input.path }
    try {
      return await invoke<RegisteredProject>('omnora_bridge_call', {
        method: 'register_project',
        params,
      })
    } catch (error) {
      throw new Error(
        typeof error === 'string' && error ? error : 'Registration failed.',
        { cause: error },
      )
    }
  }

  const response = await fetch('/api/projects', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: input.path, name: input.name || undefined }),
  })

  if (!response.ok) {
    let detail = `Request failed: ${response.status}`
    try {
      const payload: unknown = await response.json()
      if (
        typeof payload === 'object' &&
        payload !== null &&
        'detail' in payload &&
        typeof payload.detail === 'string'
      ) {
        detail = payload.detail
      }
    } catch {
      // Keep the status-based message.
    }
    throw new Error(detail)
  }

  return (await response.json()) as RegisteredProject
}
