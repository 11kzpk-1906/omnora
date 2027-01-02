import { ShieldCheck } from 'lucide-react'
import type { Diagnostic } from '../lib/api'
import { DiagnosticsPanel } from './diagnostics-panel'

export function DiagnosticsView({ diagnostics }: { diagnostics: Diagnostic[] }) {
  const warnings = diagnostics.filter((item) => item.status !== 'ok').length

  return (
    <div className="page-stack">
      <article className="panel info-panel">
        <ShieldCheck size={20} aria-hidden="true" />
        <div>
          <strong>Local runtime checks</strong>
          <p>
            Diagnostics run on this machine and never modify or execute project code.
            {diagnostics.length > 0
              ? ` ${diagnostics.length} check${diagnostics.length === 1 ? '' : 's'} reported, ${warnings} warning${warnings === 1 ? '' : 's'}.`
              : ''}
          </p>
        </div>
      </article>
      <DiagnosticsPanel
        diagnostics={diagnostics}
        title="Diagnostic checks"
        description="Runtime checks from the local Python backend"
      />
    </div>
  )
}
