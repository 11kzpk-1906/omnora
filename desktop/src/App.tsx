import { useQuery } from '@tanstack/react-query'
import { flexRender, type SortingState } from '@tanstack/react-table'
import {
  getCoreRowModel,
  getSortedRowModel,
  useLegacyTable,
} from '@tanstack/react-table/legacy'
import { motion, useReducedMotion } from 'framer-motion'
import { Suspense, lazy, useEffect, useState } from 'react'
import { RegisterProjectDialog } from './components/register-project-dialog'
import { Badge } from './components/ui/badge'
import { Button } from './components/ui/button'
import { api, type RegisteredProject } from './lib/api'
import { useThemeStore } from './lib/theme-store'

const DiagnosticsChart = lazy(() => import('./components/diagnostics-chart'))
import {
  Activity,
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ArrowUpRight,
  CheckCircle2,
  CircleHelp,
  Command,
  FolderKanban,
  Gauge,
  LayoutDashboard,
  Monitor,
  Moon,
  Plus,
  Settings,
  ShieldCheck,
  Sun,
  Terminal,
  Zap,
} from 'lucide-react'
import './App.css'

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

function ProjectsTable({ projects }: { projects: RegisteredProject[] }) {
  const [sorting, setSorting] = useState<SortingState>([{ id: 'name', desc: false }])
  const table = useLegacyTable({
    data: projects,
    columns: [
      { accessorKey: 'name', header: 'Name' },
      { accessorKey: 'path', header: 'Path' },
      {
        accessorKey: 'created_at',
        header: 'Registered',
        cell: (info) => {
          const value = String(info.getValue())
          const date = new Date(value)
          return Number.isNaN(date.getTime())
            ? value
            : date.toLocaleDateString(undefined, {
                month: 'short',
                day: 'numeric',
                year: 'numeric',
              })
        },
      },
    ],
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  return (
    <div className="table-scroll">
      <table className="projects-table">
        <thead>
          {table.getHeaderGroups().map((headerGroup) => (
            <tr key={headerGroup.id}>
              {headerGroup.headers.map((header) => {
                const sorted = header.column.getIsSorted()
                return (
                  <th
                    key={header.id}
                    aria-sort={
                      sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : undefined
                    }
                  >
                    <button
                      type="button"
                      className="sort-button"
                      onClick={header.column.getToggleSortingHandler()}
                    >
                      {flexRender(header.column.columnDef.header, header.getContext())}
                      {sorted === 'asc' ? (
                        <ArrowUp size={12} aria-hidden="true" />
                      ) : sorted === 'desc' ? (
                        <ArrowDown size={12} aria-hidden="true" />
                      ) : (
                        <ArrowUpDown size={12} aria-hidden="true" />
                      )}
                    </button>
                  </th>
                )
              })}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr key={row.id}>
              {row.getVisibleCells().map((cell) => (
                <td key={cell.id}>{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const navigation = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Projects', icon: FolderKanban },
  { label: 'Diagnostics', icon: Activity },
]

function App() {
  const theme = useThemeStore((state) => state.theme)
  const cycleTheme = useThemeStore((state) => state.cycleTheme)
  const reduceMotion = useReducedMotion()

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

  const showSkeleton = useDelayedLoading(connection === 'connecting' && dashboard === null)
  const [registerOpen, setRegisterOpen] = useState(false)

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
            <Button
              variant="ghost"
              size="icon"
              onClick={cycleTheme}
              aria-label={`Theme: ${theme}. Activate to change theme.`}
              title={`Theme: ${theme}`}
            >
              <ThemeIcon size={19} aria-hidden="true" />
            </Button>
            <Button variant="ghost" size="icon" aria-label="Help">
              <CircleHelp size={19} aria-hidden="true" />
            </Button>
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
            <Button>
              <Zap size={16} aria-hidden="true" /> Run analysis
            </Button>
          </div>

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
    <strong>{dashboard?.projects ?? '—'}</strong>
    <p>Registered projects</p>
  </motion.article>

  <motion.article className="stat-card" {...motionProps} transition={{ duration: 0.35, delay: reduceMotion ? 0 : 0.06 }}>
    <div className="stat-top"><span>DIAGNOSTICS</span><Activity size={18} /></div>
    <strong>{dashboard ? dashboard.diagnostics.length : '—'}</strong>
    <p>Runtime checks reported</p>
  </motion.article>

  <motion.article className="stat-card" {...motionProps} transition={{ duration: 0.35, delay: reduceMotion ? 0 : 0.12 }}>
    <div className="stat-top"><span>ISSUES DETECTED</span><AlertTriangle size={18} /></div>
    <strong>{dashboard?.issues ?? '—'}</strong>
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
                <Button variant="ghost" size="sm" onClick={() => setRegisterOpen(true)}>
                  <Plus size={14} aria-hidden="true" /> Add project
                </Button>
              </div>
              {dashboard && dashboard.registered_projects.length > 0 ? (
                <ProjectsTable projects={dashboard.registered_projects} />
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
                <>
                  <Suspense
                    fallback={<div className="skeleton" style={{ blockSize: 132 }} aria-hidden="true" />}
                  >
                    <DiagnosticsChart diagnostics={dashboard.diagnostics} />
                  </Suspense>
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
              <button
                type="button"
                className="action-row"
                onClick={() => setRegisterOpen(true)}
              >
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
      <RegisterProjectDialog open={registerOpen} onOpenChange={setRegisterOpen} />
    </main>
  )
}

export default App