import { useMutation } from '@tanstack/react-query'
import {
  flexRender,
  type SortingState,
} from '@tanstack/react-table'
import {
  getCoreRowModel,
  getSortedRowModel,
  useLegacyTable,
} from '@tanstack/react-table/legacy'
import {
  Activity,
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  FolderKanban,
  Plus,
  Search,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, type InspectionResponse, type RegisteredProject } from '../lib/api'
import { Button } from './ui/button'

interface ProjectsTableProps {
  projects: RegisteredProject[]
  onInspect?: (project: RegisteredProject) => void
  inspectingPath?: string | null
}

export function ProjectsTable({
  projects,
  onInspect,
  inspectingPath = null,
}: ProjectsTableProps) {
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
      ...(onInspect
        ? [
            {
              id: 'actions',
              header: 'Action',
              cell: (info: { row: { original: RegisteredProject } }) => {
                const project = info.row.original
                return (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => onInspect(project)}
                    disabled={inspectingPath === project.path}
                  >
                    <Search size={13} aria-hidden="true" />
                    {inspectingPath === project.path ? 'Inspecting' : 'Inspect'}
                  </Button>
                )
              },
            },
          ]
        : []),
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

function InspectionResult({
  project,
  report,
}: {
  project: RegisteredProject
  report: InspectionResponse
}) {
  const extensions = Object.entries(report.extension_counts).sort(
    (left, right) => right[1] - left[1],
  )
  const stats = [
    { label: 'FILES ANALYZED', value: report.files_analyzed },
    { label: 'LINES TOTAL', value: report.lines_total },
    { label: 'BLANK LINES', value: report.blank_lines },
    { label: 'TODO / FIXME', value: report.todo_markers },
    { label: 'FILES SKIPPED', value: report.files_skipped },
  ]

  return (
    <article className="panel inspection-panel" aria-live="polite">
      <div className="panel-heading">
        <div>
          <h3>Analysis: {project.name}</h3>
          <p>{report.root}</p>
        </div>
      </div>
      <div className="inspection-grid">
        {stats.map((stat) => (
          <div className="inspection-stat" key={stat.label}>
            <span>{stat.label}</span>
            <strong>{stat.value}</strong>
          </div>
        ))}
      </div>
      <div className="inspection-extensions">
        <strong>Source files by extension</strong>
        {extensions.length > 0 ? (
          <ul>
            {extensions.map(([extension, count]) => (
              <li key={extension}>
                <code>{extension}</code>
                <span>{count}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p>No supported source files were found in this directory.</p>
        )}
      </div>
      <p className="inspection-note">
        This was a bounded, read-only scan. Project files were not executed or modified.
      </p>
    </article>
  )
}

interface ProjectsViewProps {
  projects: RegisteredProject[]
  initialized: boolean
  offline: boolean
  onAddProject: () => void
  requestedInspection?: { project: RegisteredProject; token: number } | null
  onInspectionHandled?: () => void
}

export function ProjectsView({
  projects,
  initialized,
  offline,
  onAddProject,
  requestedInspection = null,
  onInspectionHandled,
}: ProjectsViewProps) {
  const mutation = useMutation({
    mutationFn: (project: RegisteredProject) => api.inspectProject(project.path),
  })
  const handledRequest = useRef<number | null>(null)

  useEffect(() => {
    if (!requestedInspection || handledRequest.current === requestedInspection.token) {
      return
    }
    handledRequest.current = requestedInspection.token
    mutation.mutate(requestedInspection.project)
    onInspectionHandled?.()
  }, [mutation, onInspectionHandled, requestedInspection])

  return (
    <div className="page-stack">
      <article className="panel">
        <div className="panel-heading">
          <div><h3>Registered projects</h3><p>Local OMNORA registry</p></div>
          <Button
            variant="ghost"
            size="sm"
            onClick={onAddProject}
            disabled={!initialized || offline}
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
        {projects.length > 0 ? (
          <ProjectsTable
            projects={projects}
            onInspect={(project) => mutation.mutate(project)}
            inspectingPath={mutation.isPending ? mutation.variables?.path ?? null : null}
          />
        ) : (
          <div className="empty-state">
            <div className="empty-icon"><FolderKanban size={22} /></div>
            <strong>
              {offline
                ? 'Local backend offline'
                : initialized
                  ? 'No projects registered'
                  : 'Local storage not initialized'}
            </strong>
            <p>
              {offline
                ? 'Reconnect to the local OMNORA backend to view projects.'
                : initialized
                  ? 'Add an existing local directory to begin inspecting projects.'
                  : 'Initialize local storage above, then add a project directory.'}
            </p>
          </div>
        )}
      </article>

      {mutation.isError ? (
        <article className="panel error-panel" role="alert">
          <AlertTriangle size={18} aria-hidden="true" />
          <div>
            <strong>Inspection failed</strong>
            <p>{mutation.error instanceof Error ? mutation.error.message : 'The project could not be inspected.'}</p>
          </div>
        </article>
      ) : null}

      {mutation.isPending ? (
        <article className="panel" aria-busy="true">
          <div className="panel-heading">
            <div>
              <h3>Inspecting {mutation.variables?.name}</h3>
              <p>Reading supported source files without executing project code.</p>
            </div>
          </div>
          <div className="skeleton" style={{ blockSize: 108, marginBlockStart: 18 }} aria-hidden="true" />
        </article>
      ) : null}

      {mutation.data && mutation.variables ? (
        <InspectionResult project={mutation.variables} report={mutation.data} />
      ) : null}

      {projects.length === 0 && !mutation.isPending ? (
        <article className="panel">
          <div className="panel-heading">
            <div>
              <h3>Read-only inspection</h3>
              <p>Registered projects stay untouched when you inspect them.</p>
            </div>
            <Activity size={18} aria-hidden="true" />
          </div>
        </article>
      ) : null}
    </div>
  )
}
