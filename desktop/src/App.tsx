import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { motion, useReducedMotion } from 'framer-motion'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { DiagnosticsPanel } from './components/diagnostics-panel'
import { DiagnosticsView } from './components/diagnostics-view'
import { ProjectsTable, ProjectsView } from './components/projects-view'
import { RegisterProjectDialog } from './components/register-project-dialog'
import { SettingsView } from './components/settings-view'
import { Button } from './components/ui/button'
import { api, type RegisteredProject } from './lib/api'
import { useThemeStore } from './lib/theme-store'
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Command,
  Database,
  FolderKanban,
  Gauge,
  LayoutDashboard,
  Monitor,
  Moon,
  Plus,
  RefreshCw,
  Settings,
  ShieldCheck,
  Sun,
  Terminal,
  Zap,
} from 'lucide-react'
import './App.css'

type Page = 'overview' | 'projects' | 'diagnostics' | 'settings'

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
  { id: 'overview' as const, label: 'Overview', icon: LayoutDashboard },
  { id: 'projects' as const, label: 'Projects', icon: FolderKanban },
  { id: 'diagnostics' as const, label: 'Diagnostics', icon: Activity },
]

const pageLabels: Record<Page, string> = {
  overview: 'Overview',
  projects: 'Projects',
  diagnostics: 'Diagnostics',
  settings: 'Settings',
}

function App() {
  const theme = useThemeStore((state) => state.theme)
  const cycleTheme = useThemeStore((state) => state.cycleTheme)
  const reduceMotion = useReducedMotion()
  const queryClient = useQueryClient()
  const [page, setPage] = useState<Page>('overview')
  const [registerOpen, setRegisterOpen] = useState(false)
  const [inspectionRequest, setInspectionRequest] = useState<{
    project: RegisteredProject
    token: number
  } | null>(null)
  const inspectionToken = useRef(0)

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    refetchInterval: 10_000,
  })
  const dashboardQuery = useQuery({
    queryKey: ['dashboard'],
    queryFn: api.dashboard,
    refetchInterval: 10_000,
  })
  const initializeMutation = useMutation({
    mutationFn: api.initializeStorage,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['health'] }),
        queryClient.invalidateQueries({ queryKey: ['dashboard'] }),
      ])
    },
  })

  const dashboard = dashboardQuery.data ?? null
  const connection =
    healthQuery.isPending || dashboardQuery.isPending
      ? 'connecting'
      : healthQuery.isSuccess &&
          healthQuery.data.status === 'healthy' &&
          !dashboardQuery.isError
        ? 'online'
        : 'offline'
  const error =
    connection === 'offline' ? 'Unable to connect to the local OMNORA API.' : null
  const offline = connection === 'offline'
  const initialized = Boolean(dashboard?.database_initialized)
  const needsInitialization =
    connection === 'online' && dashboard !== null && !dashboard.database_initialized

  const showSkeleton = useDelayedLoading(connection === 'connecting' && dashboard === null)

  useEffect(() => {
    const root = document.documentElement
    if (theme === 'system') {
      delete root.dataset.theme
    } else {
      root.dataset.theme = theme
    }
  }, [theme])

  const motionProps = reduceMotion
    ? {}
    : {
        initial: { opacity: 0, y: 12 },
        animate: { opacity: 1, y: 0 },
      }
  const ThemeIcon = theme === 'light' ? Sun : theme === 'dark' ? Moon : Monitor
  const statusMessage =
    connection === 'connecting'
      ? 'Loading dashboard from the local OMNORA API.'
      : connection === 'online'
        ? `Dashboard loaded. ${dashboard?.projects ?? 0} registered projects.`
        : 'Local OMNORA API is offline. Showing unavailable state.'

  const addProjectDisabled = !initialized || offline
  const firstRegisteredProject = dashboard?.registered_projects[0]

  const runAnalysis = () => {
    if (firstRegisteredProject) {
      inspectionToken.current += 1
      setInspectionRequest({
        project: firstRegisteredProject,
        token: inspectionToken.current,
      })
    }
    setPage('projects')
  }

  let heading: ReactNode
  if (page === 'overview') {
    heading = (
      <div className="page-heading">
        <div>
          <div className="eyebrow">MONITORING CENTER</div>
          <h1>{greetingForHour()}</h1>
          <p>Your systems, projects and diagnostics at a glance.</p>
        </div>
        <Button
          onClick={runAnalysis}
          disabled={!initialized || offline}
          title={
            offline
              ? 'The local OMNORA backend is offline.'
              : initialized
                ? firstRegisteredProject
                  ? `Inspect ${firstRegisteredProject.name}`
                  : 'Add a project to analyze'
                : 'Initialize local storage first.'
          }
        >
          <Zap size={16} aria-hidden="true" /> Run analysis
        </Button>
      </div>
    )
  } else if (page === 'projects') {
    heading = (
      <div className="page-heading">
        <div>
          <div className="eyebrow">PROJECT REGISTRY</div>
          <h1>Projects</h1>
          <p>Inspect registered local projects without executing or modifying their files.</p>
        </div>
        <Button
          onClick={() => setRegisterOpen(true)}
          disabled={addProjectDisabled}
          title={
            offline
              ? 'The local OMNORA backend is offline.'
              : initialized
                ? undefined
                : 'Initialize local storage first.'
          }
        >
          <Plus size={16} aria-hidden="true" /> Add project
        </Button>
      </div>
    )
  } else if (page === 'diagnostics') {
    heading = (
      <div className="page-heading">
        <div>
          <div className="eyebrow">RUNTIME CHECKS</div>
          <h1>Diagnostics</h1>
          <p>Review local runtime health, native acceleration, and storage readiness.</p>
        </div>
        <Button
          onClick={() => void dashboardQuery.refetch()}
          disabled={dashboardQuery.isFetching && dashboard === null}
        >
          <RefreshCw size={16} aria-hidden="true" /> Refresh diagnostics
        </Button>
      </div>
    )
  } else {
    heading = (
      <div className="page-heading">
        <div>
          <div className="eyebrow">PREFERENCES</div>
          <h1>Settings</h1>
          <p>Configure how OMNORA looks and review local workspace behavior.</p>
        </div>
      </div>
    )
  }

  return (
    <main className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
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
          {navigation.map(({ id, label, icon: Icon }) => (
            <button
              type="button"
              className={`nav-item ${page === id ? 'active' : ''}`}
              key={id}
              aria-current={page === id ? 'page' : undefined}
              onClick={() => setPage(id)}
            >
              <Icon size={18} aria-hidden="true" />
              {label}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <button
            type="button"
            className={`nav-item ${page === 'settings' ? 'active' : ''}`}
            aria-current={page === 'settings' ? 'page' : undefined}
            onClick={() => setPage('settings')}
          >
            <Settings size={18} aria-hidden="true" /> Settings
          </button>
          <div className="profile">
            <div className="avatar">O</div>
            <div><strong>Local Workspace</strong><span>Personal instance</span></div>
          </div>
        </div>
      </aside>

      <section className="main-content" id="main-content" tabIndex={-1}>
        <header className="topbar">
          <nav className="breadcrumb" aria-label="Breadcrumb">
            Workspace <span aria-hidden="true">/</span> {pageLabels[page]}
          </nav>
          <div className="top-actions">
            <span className={`local-status ${connection}`}>
              <span aria-hidden="true" />{' '}
              {connection === 'online' ? 'API CONNECTED' : connection === 'offline' ? 'API OFFLINE' : 'CONNECTING'}
            </span>
            <Button
              variant="ghost"
              size="icon"
              onClick={cycleTheme}
              aria-label={`Theme: ${theme}. Activate to change theme.`}
              title={`Theme: ${theme}`}
            >
              <ThemeIcon size={19} aria-hidden="true" />
            </Button>
          </div>
        </header>

        <div className="dashboard" aria-busy={connection === 'connecting' || initializeMutation.isPending}>
          <p role="status" className="sr-only">
            {statusMessage}
          </p>
          {heading}

          {needsInitialization ? (
            <section className="setup-banner" aria-labelledby="setup-title">
              <div className="setup-banner-icon"><Database size={20} aria-hidden="true" /></div>
              <div className="setup-banner-copy">
                <strong id="setup-title">Local storage needs initialization</strong>
                <p>
                  Create the local OMNORA SQLite database to register and inspect projects.
                  No project files are scanned during setup.
                </p>
                {initializeMutation.isError ? (
                  <p className="form-error" role="alert">
                    {initializeMutation.error instanceof Error
                      ? initializeMutation.error.message
                      : 'The local database could not be initialized.'}
                  </p>
                ) : null}
              </div>
              <Button
                onClick={() => initializeMutation.mutate()}
                disabled={initializeMutation.isPending}
              >
                {initializeMutation.isPending ? 'Initializing...' : 'Initialize local storage'}
              </Button>
            </section>
          ) : null}

          {page === 'overview' ? (
            <>
              <motion.section className="welcome-card" {...motionProps}>
                <div>
                  <div className="welcome-tag"><ShieldCheck size={15} /> LOCAL-FIRST INTELLIGENCE</div>
                  <h2>Clarity over complexity.</h2>
                  <p>Understand your projects, identify potential risks and make better technical decisions.</p>
                  <span className="welcome-note">YOUR DATA STAYS ON YOUR MACHINE.</span>
                </div>
                <div className="welcome-graphic"><Gauge size={100} strokeWidth={0.8} /></div>
              </motion.section>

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
                    <motion.article className="stat-card" {...motionProps} transition={{ duration: 0.35, delay: 0 }}>
                      <div className="stat-top"><span>PROJECTS</span><FolderKanban size={18} /></div>
                      <strong>{dashboard?.projects ?? '-'}</strong>
                      <p>Registered projects</p>
                    </motion.article>

                    <motion.article className="stat-card" {...motionProps} transition={{ duration: 0.35, delay: reduceMotion ? 0 : 0.06 }}>
                      <div className="stat-top"><span>DIAGNOSTICS</span><Activity size={18} /></div>
                      <strong>{dashboard ? dashboard.diagnostics.length : '-'}</strong>
                      <p>Runtime checks reported</p>
                    </motion.article>

                    <motion.article className="stat-card" {...motionProps} transition={{ duration: 0.35, delay: reduceMotion ? 0 : 0.12 }}>
                      <div className="stat-top"><span>ISSUES DETECTED</span><AlertTriangle size={18} /></div>
                      <strong>{dashboard?.issues ?? '-'}</strong>
                      <p>Detected project issues</p>
                    </motion.article>

                    <motion.article className="stat-card" {...motionProps} transition={{ duration: 0.35, delay: reduceMotion ? 0 : 0.18 }}>
                      <div className="stat-top"><span>API STATUS</span><CheckCircle2 size={18} /></div>
                      <strong className={`status-text ${connection}`}>
                        {connection === 'online' ? 'Online' : connection === 'offline' ? 'Offline' : 'Connecting'}
                      </strong>
                      <p>{error ?? 'Local Python backend'}</p>
                    </motion.article>
                  </>
                )}
              </section>

              <section className="bottom-grid">
                <article className="panel">
                  <div className="panel-heading">
                    <div><h3>Registered projects</h3><p>Local OMNORA registry</p></div>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setRegisterOpen(true)}
                      disabled={addProjectDisabled}
                      title={
                        offline
                          ? 'The local OMNORA backend is offline.'
                          : initialized
                            ? undefined
                            : 'Initialize local storage first.'
                      }
                    >
                      <Plus size={14} aria-hidden="true" /> Add project
                    </Button>
                  </div>
                  {dashboard && dashboard.registered_projects.length > 0 ? (
                    <ProjectsTable projects={dashboard.registered_projects} />
                  ) : (
                    <div className="empty-state">
                      <div className="empty-icon"><Activity size={22} /></div>
                      <strong>
                        {dashboard && !dashboard.database_initialized
                          ? 'Local storage not initialized'
                          : 'Nothing here yet'}
                      </strong>
                      <p>
                        {dashboard
                          ? dashboard.database_initialized
                            ? 'Add a local project directory to see it here.'
                            : 'Initialize local storage above to start registering projects.'
                          : 'Connect the local backend to load registered projects.'}
                      </p>
                    </div>
                  )}
                </article>

                <div className="stack">
                  <DiagnosticsPanel diagnostics={dashboard?.diagnostics ?? []} />

                  <article className="panel">
                    <div className="panel-heading">
                      <div><h3>Quick actions</h3><p>Get started with OMNORA</p></div>
                    </div>
                    <button
                      type="button"
                      className="action-row"
                      onClick={() => setRegisterOpen(true)}
                      disabled={addProjectDisabled}
                    >
                      <div className="action-icon"><FolderKanban size={18} /></div>
                      <div><strong>Add a project</strong><span>Register a local project</span></div>
                      <ArrowUpRight size={16} />
                    </button>
                    <button
                      type="button"
                      className="action-row"
                      onClick={() => setPage('diagnostics')}
                    >
                      <div className="action-icon"><Terminal size={18} /></div>
                      <div><strong>Run diagnostics</strong><span>Inspect runtime health</span></div>
                      <ArrowUpRight size={16} />
                    </button>
                  </article>
                </div>
              </section>
            </>
          ) : null}

          {page === 'projects' ? (
            <ProjectsView
              projects={dashboard?.registered_projects ?? []}
              initialized={initialized}
              offline={offline}
              onAddProject={() => setRegisterOpen(true)}
              requestedInspection={inspectionRequest}
              onInspectionHandled={() => setInspectionRequest(null)}
            />
          ) : null}

          {page === 'diagnostics' ? (
            <DiagnosticsView diagnostics={dashboard?.diagnostics ?? []} />
          ) : null}

          {page === 'settings' ? <SettingsView /> : null}

          <footer>OMNORA <span>•</span> LOCAL-FIRST BY DESIGN <span>•</span> DEVELOPMENT BUILD</footer>
        </div>
      </section>
      <RegisterProjectDialog open={registerOpen} onOpenChange={setRegisterOpen} />
    </main>
  )
}

export default App
