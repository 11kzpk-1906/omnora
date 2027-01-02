import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import { Suspense, lazy } from 'react'
import type { Diagnostic } from '../lib/api'
import { Badge } from './ui/badge'

const DiagnosticsChart = lazy(() => import('./diagnostics-chart'))

interface DiagnosticsPanelProps {
  diagnostics: Diagnostic[]
  title?: string
  description?: string
}

export function DiagnosticsPanel({
  diagnostics,
  title = 'Diagnostics',
  description = 'Runtime checks from the local API',
}: DiagnosticsPanelProps) {
  return (
    <article className="panel">
      <div className="panel-heading">
        <div><h3>{title}</h3><p>{description}</p></div>
      </div>
      {diagnostics.length > 0 ? (
        <>
          <Suspense
            fallback={<div className="skeleton" style={{ blockSize: 132 }} aria-hidden="true" />}
          >
            <DiagnosticsChart diagnostics={diagnostics} />
          </Suspense>
          <ul className="diagnostic-list">
            {diagnostics.map((item) => (
              <li key={item.name}>
                {item.status === 'ok' ? (
                  <CheckCircle2 size={18} className="diag-ok" aria-hidden="true" />
                ) : (
                  <AlertTriangle size={18} className="diag-warning" aria-hidden="true" />
                )}
                <div>
                  <strong>
                    {item.name}{' '}
                    <Badge
                      variant={item.status === 'ok' ? 'success' : 'warning'}
                      className="diag-badge"
                    >
                      {item.status}
                    </Badge>
                  </strong>
                  <span className="diag-details">{item.details}</span>
                </div>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <div className="empty-state">
          <div className="empty-icon"><AlertTriangle size={22} /></div>
          <strong>No diagnostics yet</strong>
          <p>The local OMNORA backend reported no diagnostic checks.</p>
        </div>
      )}
    </article>
  )
}
