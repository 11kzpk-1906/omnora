import type { RegisteredProject } from './api'

export interface RegisterProjectInput {
  path: string
  name?: string
}

/**
 * Register a project through the local Python API.
 * Kept separate from lib/api.ts (read-only dashboard calls) so the
 * native-bridge transport can adopt writes independently.
 */
export async function registerProject(
  input: RegisterProjectInput,
): Promise<RegisteredProject> {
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
