import { useEffect, useState } from 'react'
import { api, type DashboardResponse } from './lib/api'
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  CircleHelp,
  Command,
  FolderKanban,
  Gauge,
  LayoutDashboard,
  Monitor,
  Moon,
  Settings,
  ShieldCheck,
  Sun,
  Terminal,
  Zap,
} from 'lucide-react'
import './App.css'

type ThemePreference = 'system' | 'light' | 'dark'

function greetingForHour(): string {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning.'
  if (hour < 18) return 'Good afternoon.'
  return 'Good evening.'
}

/** Delay skeletons so fast local responses never flash them. */
function useDelayedLoading(loading: boolean, delay = 300): boolean {
  const [delayElapsed, setDelayElapsed] = useState(false)
  useEffect(() => {
    if (!loading) return
    const timer = window.setTimeout(() => setDelayElapsed(true), delay)
    return () => window.clearTimeout(timer)
  }, [loading, delay])
  return loading && delayElapsed
}

function StatCardSkeleton() {
  return (
    <article className="stat-card" aria-hidden="true">
      <div className="skeleton" style={{ blockSize: 11, inlineSize: '45%' }} />
      <div className="skeleton skeleton-value" />
      <div className="skeleton skeleton-label" />
    </article>
  )
}

const navigation = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Projects', icon: FolderKanban },
  { label: 'Diagnostics', icon: Activity },
]

function App() {
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null)
  const [connection, setConnection] = useState<'connecting' | 'online' | 'offline'>('connecting')
  const [error, setError] = useState<string | null>(null)
  const [theme, setTheme] = useState<ThemePreference>(() => {
    try {
      const stored = window.localStorage.getItem('omnora-theme')
      return stored === 'light' || stored === 'dark' ? stored : 'system'
    } catch {
      return 'system'
    }
  })
  const showSkeleton = useDelayedLoading(connection === 'connecting' && dashboard === null)

  useEffect(() => {
    const root = document.documentElement
    if (theme === 'system') {
      delete root.dataset.theme
    } else {
      root.dataset.theme = theme
    }
    try {
      if (theme === 'system') window.localStorage.removeItem('omnora-theme')
      else window.localStorage.setItem('omnora-theme', theme)
    } catch {
      // Storage unavailable; theme still applies for this session.
    }
  }, [theme])

  const cycleTheme = () => {
    setTheme((current) =>
      current === 'system' ? 'light' : current === 'light' ? 'dark' : 'system',
    )
  }

useEffect(() => {
  let active = true

  const loadDashboard = async () => {
    try {
      const [health, data] = await Promise.all([
        api.health(),
        api.dashboard(),
      ])

      if (!active) return

      setDashboard(data)
      setConnection(health.status === 'healthy' ? 'online' : 'offline')
      setError(null)
    } catch {
      if (!active) return

      setConnection('offline')
      setError('Unable to connect to the local OMNORA API.')
    }
  }

  loadDashboard()

  const interval = window.setInterval(loadDashboard, 10000)

  return () => {
    active = false
    window.clearInterval(interval)
  }
}, [])
  const ThemeIcon = theme === 'light' ? Sun : theme === 'dark' ? Moon : Monitor
  const statusMessage =
    connection === 'connecting'
      ? 'Loading dashboard from the local OMNORA API.'
      : connection === 'online'
        ? `Dashboard loaded. ${dashboard?.projects ?? 0} registered projects.`
        : 'Local OMNORA API is offline. Showing unavailable state.'

  return (
    <main className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to overview
      </a>
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon"><Command size={21} /></div>
          <div>
            <h2>OMNORA</h2>
            <span>INTELLIGENCE PLATFORM</span>
          </div>
        </div>

        <div className="workspace-label">WORKSPACE</div>
        <nav>
          {navigation.map(({ label, icon: Icon }, index) => (
            <button
              type="button"
              className={`nav-item ${index === 0 ? 'active' : ''}`}
              key={label}
              aria-current={index === 0 ? 'page' : undefined}
            >
              <Icon size={18} aria-hidden="true" />
              {label}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <button type="button" className="nav-item"><Settings size={18} aria-hidden="true" /> Settings</button>
          <div className="profile">
            <div className="avatar">O</div>
            <div><strong>Local Workspace</strong><span>Personal instance</span></div>
          </div>
        </div>
      </aside>

      <section className="main-content" id="main-content" tabIndex={-1}>
        <header className="topbar">
          <nav className="breadcrumb" aria-label="Breadcrumb">
            Workspace <span aria-hidden="true">/</span> Overview
          </nav>
          <div className="top-actions">
            <span className={`local-status ${connection}`}>
              <span aria-hidden="true" />{' '}
              {connection === 'online' ? 'API CONNECTED' : connection === 'offline' ? 'API OFFLINE' : 'CONNECTING'}
            </span>
            <button
              type="button"
              className="icon-button"
              onClick={cycleTheme}
              aria-label={`Theme: ${theme}. Activate to change theme.`}
              title={`Theme: ${theme}`}
            >
              <ThemeIcon size={19} aria-hidden="true" />
            </button>
            <button type="button" className="icon-button" aria-label="Help">
              <CircleHelp size={19} aria-hidden="true" />
            </button>
          </div>
        </header>

        <div className="dashboard" aria-busy={connection === 'connecting'}>
          <p role="status" className="sr-only">
            {statusMessage}
          </p>
          <div className="page-heading">
            <div>
              <div className="eyebrow">MONITORING CENTER</div>
              <h1>{greetingForHour()}</h1>
              <p>Your systems, projects and diagnostics at a glance.</p>
            </div>
            <button type="button" className="primary-button"><Zap size={16} aria-hidden="true" /> Run analysis</button>
          </div>

          <section className="welcome-card">
            <div>
              <div className="welcome-tag"><ShieldCheck size={15} /> LOCAL-FIRST INTELLIGENCE</div>
              <h2>Clarity over complexity.</h2>
              <p>Understand your projects, identify potential risks and make better technical decisions.</p>
              <span className="welcome-note">YOUR DATA STAYS ON YOUR MACHINE.</span>
            </div>
            <div className="welcome-graphic"><Gauge size={100} strokeWidth={0.8} /></div>
          </section>

          <div className="section-heading">
            <h3>System overview</h3>
            <span>LIVE WORKSPACE</span>
          </div>

          <section className="stats-grid" aria-hidden={showSkeleton || undefined}>
            {showSkeleton ? (
              <>
                <StatCardSkeleton />
                <StatCardSkeleton />
                <StatCardSkeleton />
                <StatCardSkeleton />
              </>
            ) : (
              <>
  <article className="stat-card">
    <div className="stat-top"><span>PROJECTS</span><FolderKanban size={18} /></div>
    <strong>{dashboard?.projects ?? '—'}</strong>
    <p>Registered projects</p>
  </article>

  <article className="stat-card">
    <div className="stat-top"><span>DIAGNOSTICS</span><Activity size={18} /></div>
    <strong>{dashboard ? dashboard.diagnostics.length : '—'}</strong>
    <p>Runtime checks reported</p>
  </article>

  <article className="stat-card">
    <div className="stat-top"><span>ISSUES DETECTED</span><AlertTriangle size={18} /></div>
    <strong>{dashboard?.issues ?? '—'}</strong>
    <p>Detected project issues</p>
  </article>

  <article className="stat-card">
    <div className="stat-top"><span>API STATUS</span><CheckCircle2 size={18} /></div>
    <strong className={`status-text ${connection}`}>
      {connection === 'online' ? 'Online' : connection === 'offline' ? 'Offline' : 'Connecting'}
    </strong>
    <p>{error ?? 'Local Python backend'}</p>
  </article>
              </>
            )}
</section>

          <section className="bottom-grid">
            <article className="panel">
              <div className="panel-heading">
                <div><h3>Registered projects</h3><p>Local OMNORA registry</p></div>
                <button className="text-button">View all <ArrowUpRight size={15} /></button>
              </div>
              {dashboard && dashboard.registered_projects.length > 0 ? (
                <ul className="project-list">
                  {dashboard.registered_projects.map((project) => (
                    <li key={project.id}>
                      <div className="action-icon"><FolderKanban size={18} /></div>
                      <div>
                        <strong>{project.name}</strong>
                        <span>{project.path}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="empty-state">
                  <div className="empty-icon"><Activity size={22} /></div>
                  <strong>Nothing here yet</strong>
                  <p>
                    {dashboard
                      ? 'Register a project with omnora register-project to see it here.'
                      : 'Connect the local API to load registered projects.'}
                  </p>
                </div>
              )}
            </article>

            <div className="stack">
            <article className="panel">
              <div className="panel-heading">
                <div><h3>Diagnostics</h3><p>Runtime checks from the local API</p></div>
              </div>
              {dashboard && dashboard.diagnostics.length > 0 ? (
                <ul className="diagnostic-list">
                  {dashboard.diagnostics.map((item) => (
                    <li key={item.name}>
                      {item.status === 'ok' ? (
                        <CheckCircle2 size={18} className="diag-ok" aria-hidden="true" />
                      ) : (
                        <AlertTriangle size={18} className="diag-warning" aria-hidden="true" />
                      )}
                      <div>
                        <strong>
                          {item.name}
                          <span className="sr-only">: {item.status}</span>
                        </strong>
                        <span>{item.details}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="empty-state">
                  <div className="empty-icon"><Activity size={22} aria-hidden="true" /></div>
                  <strong>No diagnostics yet</strong>
                  <p>
                    {dashboard
                      ? 'The API reported no diagnostic checks.'
                      : 'Connect the local API to load diagnostic checks.'}
                  </p>
                </div>
              )}
            </article>

            <article className="panel">
              <div className="panel-heading">
                <div><h3>Quick actions</h3><p>Get started with OMNORA</p></div>
              </div>
              <button type="button" className="action-row">
                <div className="action-icon"><FolderKanban size={18} /></div>
                <div><strong>Add a project</strong><span>Register a local project</span></div>
                <ArrowUpRight size={16} />
              </button>
              <button type="button" className="action-row">
                <div className="action-icon"><Terminal size={18} /></div>
                <div><strong>Run diagnostics</strong><span>Inspect project health</span></div>
                <ArrowUpRight size={16} />
              </button>
            </article>
            </div>
          </section>

          <footer>OMNORA <span>•</span> LOCAL-FIRST BY DESIGN <span>•</span> DEVELOPMENT BUILD</footer>
        </div>
      </section>
    </main>
  )
}

export default App