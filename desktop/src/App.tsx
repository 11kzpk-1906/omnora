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
  Settings,
  ShieldCheck,
  Terminal,
  Zap,
} from 'lucide-react'
import './App.css'

const navigation = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Projects', icon: FolderKanban },
  { label: 'Diagnostics', icon: Activity },
]

function App() {
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null)
const [connection, setConnection] = useState<'connecting' | 'online' | 'offline'>('connecting')
const [error, setError] = useState<string | null>(null)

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
  return (
    <main className="app-shell">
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
            <button className={`nav-item ${index === 0 ? 'active' : ''}`} key={label}>
              <Icon size={18} />
              {label}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <button className="nav-item"><Settings size={18} /> Settings</button>
          <div className="profile">
            <div className="avatar">O</div>
            <div><strong>Local Workspace</strong><span>Personal instance</span></div>
          </div>
        </div>
      </aside>

      <section className="main-content">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> Overview</div>
          <div className="top-actions">
          <span className={`local-status ${connection}`}>
  <span /> {connection === 'online' ? 'API CONNECTED' : connection === 'offline' ? 'API OFFLINE' : 'CONNECTING'}
</span>
            <button className="icon-button" aria-label="Help"><CircleHelp size={19} /></button>
          </div>
        </header>

        <div className="dashboard">
          <div className="page-heading">
            <div>
              <div className="eyebrow">MONITORING CENTER</div>
              <h1>Good evening.</h1>
              <p>Your systems, projects and diagnostics at a glance.</p>
            </div>
            <button className="primary-button"><Zap size={16} /> Run analysis</button>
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

          <section className="stats-grid">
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
    <strong className="status-text">
      {connection === 'online' ? 'Online' : connection === 'offline' ? 'Offline' : 'Connecting'}
    </strong>
    <p>{error ?? 'Local Python backend'}</p>
  </article>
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

            <article className="panel">
              <div className="panel-heading">
                <div><h3>Quick actions</h3><p>Get started with OMNORA</p></div>
              </div>
              <button className="action-row">
                <div className="action-icon"><FolderKanban size={18} /></div>
                <div><strong>Add a project</strong><span>Register a local project</span></div>
                <ArrowUpRight size={16} />
              </button>
              <button className="action-row">
                <div className="action-icon"><Terminal size={18} /></div>
                <div><strong>Run diagnostics</strong><span>Inspect project health</span></div>
                <ArrowUpRight size={16} />
              </button>
            </article>
          </section>

          <footer>OMNORA <span>•</span> LOCAL-FIRST BY DESIGN <span>•</span> DEVELOPMENT BUILD</footer>
        </div>
      </section>
    </main>
  )
}

export default App