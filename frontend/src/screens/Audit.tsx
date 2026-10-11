import { useCallback, useEffect, useState } from 'react'
import { mockApi, ApiError } from '../api/mock'
import type { AuditEvent, AuditFilter } from '../api/types'
import { useAuth } from '../auth/useAuth'
import { RoleBadge } from '../components/RoleBadge'
import type { Role } from '../auth/context'

const ACTION_LABELS: Record<AuditEvent['action'], string> = {
  sign_in: 'Sign in',
  query: 'Copilot query',
  document_view: 'Document viewed',
  document_upload: 'Document uploaded',
  document_delete: 'Document deleted',
  document_restore: 'Document restored',
  role_change: 'Role changed',
  permission_denied: 'Permission denied',
}

function formatTime(iso: string) {
  return new Date(iso).toLocaleString('en-AU', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function Audit() {
  const { user } = useAuth()
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [filter, setFilter] = useState<AuditFilter>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<AuditEvent | null>(null)

  const load = useCallback(() => {
    mockApi
      .listAuditEvents(filter, {
        role: user?.role ?? 'employee',
        department: user?.department ?? '',
      })
      .then((rows) => {
        setError(null)
        setEvents(rows)
        setLoading(false)
      })
      .catch((err) => {
        setError(
          err instanceof ApiError && err.status === 403
            ? 'You do not have permission to view the audit log.'
            : 'Could not load the audit log. Please try again.'
        )
        setEvents([])
        setLoading(false)
      })
  }, [user, filter])

  useEffect(() => {
    load()
  }, [load])

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-xl font-semibold">Audit log</h2>
        <p className="mt-1 text-sm text-muted">
          Every action is recorded, including denied ones. Entries cannot be
          edited or removed.
        </p>
      </div>

      <div className="flex flex-wrap gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor="outcome" className="text-sm font-semibold">
            Outcome
          </label>
          <select
            id="outcome"
            value={filter.outcome ?? ''}
            onChange={(e) =>
              setFilter((f) => ({
                ...f,
                outcome: (e.target.value || undefined) as AuditFilter['outcome'],
              }))
            }
            className="min-h-11 rounded border border-line px-2 text-sm"
          >
            <option value="">All outcomes</option>
            <option value="success">Success</option>
            <option value="denied">Denied</option>
            <option value="failed">Failed</option>
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="action" className="text-sm font-semibold">
            Action
          </label>
          <select
            id="action"
            value={filter.action ?? ''}
            onChange={(e) =>
              setFilter((f) => ({
                ...f,
                action: (e.target.value || undefined) as AuditEvent['action'],
              }))
            }
            className="min-h-11 rounded border border-line px-2 text-sm"
          >
            <option value="">All actions</option>
            {Object.entries(ACTION_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading && <p className="text-sm text-muted">Loading audit log…</p>}
      {error && <p className="text-sm text-deny">{error}</p>}

      {!loading && !error && events.length === 0 && (
        <p className="text-sm text-muted">No events match those filters.</p>
      )}

      {!loading && !error && events.length > 0 && (
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="py-2 pr-4 font-semibold">When</th>
              <th scope="col" className="py-2 pr-4 font-semibold">Who</th>
              <th scope="col" className="py-2 pr-4 font-semibold">Role at time</th>
              <th scope="col" className="py-2 pr-4 font-semibold">Action</th>
              <th scope="col" className="py-2 pr-4 font-semibold">Outcome</th>
              <th scope="col" className="py-2 font-semibold">Details</th>
            </tr>
          </thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.id} className="border-b border-line">
                <td className="py-2 pr-4 whitespace-nowrap text-muted">
                  {formatTime(e.timestamp)}
                </td>
                <td className="py-2 pr-4">{e.actorName}</td>
                <td className="py-2 pr-4">
                  <RoleBadge role={e.actorRole as Role} />
                </td>
                <td className="py-2 pr-4">{ACTION_LABELS[e.action]}</td>
                <td className="py-2 pr-4">
                  {e.outcome === 'denied' ? (
                    <span className="font-semibold text-deny">Denied</span>
                  ) : e.outcome === 'failed' ? (
                    <span className="text-warn">Failed</span>
                  ) : (
                    <span className="text-muted">Success</span>
                  )}
                </td>
                <td className="py-2">
                  <button
                    type="button"
                    onClick={() => setSelected(e)}
                    className="text-sm text-brand underline"
                  >
                    View
                    <span className="sr-only">
                      {' '}details for {ACTION_LABELS[e.action]} by {e.actorName}
                    </span>
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {selected && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="event-title"
          className="fixed inset-0 flex items-center justify-center bg-ink/40 p-4"
        >
          <div className="w-full max-w-md rounded-md border border-line bg-white p-5">
            <h3 id="event-title" className="font-semibold">
              {ACTION_LABELS[selected.action]}
            </h3>
            <dl className="mt-3 flex flex-col gap-2 text-sm">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">When</dt>
                <dd>{formatTime(selected.timestamp)}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Actor</dt>
                <dd>{selected.actorName} · {selected.actorEmail}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Role at time of action</dt>
                <dd><RoleBadge role={selected.actorRole as Role} /></dd>
              </div>
              {selected.target && (
                <div>
                  <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Target</dt>
                  <dd>{selected.target}</dd>
                </div>
              )}
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Outcome</dt>
                <dd className="capitalize">{selected.outcome}</dd>
              </div>
              {selected.detail && (
                <div>
                  <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Detail</dt>
                  <dd>{selected.detail}</dd>
                </div>
              )}
            </dl>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="mt-4 rounded-md border border-line px-4 py-2 text-sm font-semibold hover:bg-paper"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
