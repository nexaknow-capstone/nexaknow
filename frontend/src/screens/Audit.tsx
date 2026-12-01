import { useEffect, useId, useState } from 'react'
import {
  MAX_AUDIT_EVENTS,
  MAX_REPORT_EVENTS,
  exportAuditReport,
  listAuditEvents,
  type AuditEvent,
  type AuditFilter,
  type AuditOutcome,
  type ReportFormat,
} from '../api/audit'
import { listDeletedDocuments } from '../api/deletion'
import { listDocuments } from '../api/documents'
import { ApiError } from '../api/http'
import { listUsers, type ManagedUser } from '../api/users'
import { useAuth } from '../auth/useAuth'
import { Button } from '../components/Button'
import { PERIOD_LABELS, periodRange, type Period } from './auditPeriod'
import { describeActor, describeTarget, type AuditLookups } from './auditTargets'
import { formatDepartment, type LoadProblem } from './documentDisplay'

/** Readable names for the actions the backend records today. An action
 *  not listed here is shown by its stored name, never hidden. */
const ACTION_LABELS: Record<string, string> = {
  'user.provision': 'User provisioned',
  'user.job_title_change': 'Job title changed',
  'document.upload': 'Document uploaded',
  'document.approve': 'Document approved',
  'document.reject': 'Document rejected',
  'document.upload_blocked': 'Upload blocked by malware scan',
  'document.scan_failed': 'Upload not scanned',
  'audit.read': 'Audit log read',
  'user.list': 'User list viewed',
  'user.access_change': 'Role or department changed',
  'user.disable': 'Account disabled',
  'user.enable': 'Account re-enabled',
  'user.disabled_access': 'Disabled account refused',
  'user.id_correction_from': 'User id corrected (old id)',
  'user.id_correction_to': 'User id corrected (new id)',
  'document.download': 'Document downloaded',
  'document.delete': 'Document deleted',
  'document.restore': 'Document restored',
  'document.request_deletion': 'Deletion requested',
  'document.cancel_deletion_request': 'Deletion request cancelled',
  'document.reject_deletion_request': 'Deletion request rejected',
  'document.approve_deletion_request': 'Deletion request approved',
  'document.request_purge': 'Permanent deletion ordered',
  'document.purge': 'Document permanently deleted',
  'document.list_deleted': 'Deleted documents viewed',
  'knowledge.reindex': 'Document reindexed',
  'ai.ask': 'Copilot question',
  'ai.conversation_read': 'Conversation opened',
  'ai.conversation_delete': 'Conversation deleted',
  'audit.export': 'Audit report generated',
}

/** An action's label; one this screen does not know yet is written as
 *  words ("document.archive" is "Document archive"), never as its stored
 *  name. The stored name stays in the event and the API. */
function actionLabel(action: string): string {
  const known = ACTION_LABELS[action]
  if (known) return known
  const words = action.split(/[._]+/).filter(Boolean).join(' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** The event id and exact time, to find this event in the stored trail;
 *  actor and target ids stay in the data and are never shown. Rendered only
 *  once opened, so a long list carries no hidden details. */
function EventDetails({ event }: { event: AuditEvent }) {
  const [open, setOpen] = useState(false)
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="cursor-pointer text-sm text-muted">Details</summary>
      {open && (
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
          <dt className="text-muted">Event ID</dt>
          <dd className="font-mono break-all">{event.id}</dd>
          <dt className="text-muted">Recorded (UTC)</dt>
          <dd className="font-mono break-all">{event.occurredAt}</dd>
          <dt className="text-muted">Action</dt>
          <dd>{actionLabel(event.action)}</dd>
          <dt className="text-muted">Department</dt>
          <dd>{event.department ? formatDepartment(event.department) : 'Not recorded'}</dd>
        </dl>
      )}
    </details>
  )
}

const OUTCOME_LABELS: Record<AuditOutcome, string> = {
  success: 'Success',
  denied: 'Denied',
  failed: 'Failed',
}

type Load =
  | { kind: 'loading' }
  | { kind: 'ready'; events: AuditEvent[] }
  | { kind: 'error'; problem: LoadProblem }

type ReportState =
  | { kind: 'idle' }
  | { kind: 'choosing' }
  | { kind: 'generating' }
  | { kind: 'done'; events: number }
  | { kind: 'failed'; message: string }

const TOO_MANY_EVENTS = 'More than 10000 events match these filters. Narrow them to export a report.'

function describeReportError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.kind === 'no-token' || error.status === 401) {
      return 'Your session has expired. Sign in again to generate a report.'
    }
    if (error.status === 403) return 'You do not have access to the audit log.'
    if (error.status === 429) return 'You have generated 10 reports in the last hour. Try again later.'
    if (error.status === 422 && error.detail === TOO_MANY_EVENTS) {
      return `More than ${MAX_REPORT_EVENTS.toLocaleString('en-AU')} events match these filters. Narrow them to generate a report.`
    }
  }
  return 'The report could not be generated. Please try again.'
}

const TRIGGER =
  'inline-flex items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold min-h-11 ' +
  'disabled:cursor-not-allowed disabled:opacity-60 bg-brand text-white hover:opacity-90'

/**
 * Generate Report (docs/decisions/0036): a file of every event matching the
 * screen's active filters, not only the rows shown, built by the backend.
 * Disabled while there is nothing to report.
 */
function ReportButton({ filter, disabled }: { filter: AuditFilter; disabled: boolean }) {
  const { getToken } = useAuth()
  const [state, setState] = useState<ReportState>({ kind: 'idle' })
  const formatsId = useId()

  async function generate(format: ReportFormat) {
    setState({ kind: 'generating' })
    try {
      const report = await exportAuditReport(getToken, filter, format)
      const url = URL.createObjectURL(report.blob)
      const link = window.document.createElement('a')
      link.href = url
      link.download = report.filename
      link.click()
      URL.revokeObjectURL(url)
      setState({ kind: 'done', events: report.events })
    } catch (error: unknown) {
      setState({ kind: 'failed', message: describeReportError(error) })
    }
  }

  const generating = state.kind === 'generating'
  return (
    <div className="flex flex-col items-start gap-2">
      <button
        type="button"
        className={TRIGGER}
        disabled={disabled || generating}
        aria-expanded={state.kind === 'choosing'}
        aria-controls={formatsId}
        onClick={() => setState(state.kind === 'choosing' ? { kind: 'idle' } : { kind: 'choosing' })}
      >
        {generating ? 'Generating…' : 'Generate Report'}
      </button>
      {state.kind === 'choosing' && (
        <div id={formatsId} role="group" aria-label="Report format" className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => generate('csv')}>CSV</Button>
          <Button variant="secondary" onClick={() => generate('xlsx')}>Excel (.xlsx)</Button>
        </div>
      )}
      {state.kind === 'done' && (
        <p role="status" className="text-sm text-ok">
          Report downloaded ({state.events} {state.events === 1 ? 'event' : 'events'}).
        </p>
      )}
      {state.kind === 'failed' && <p role="alert" className="text-sm text-deny">{state.message}</p>}
    </div>
  )
}

function describeAuditError(error: unknown): LoadProblem {
  if (error instanceof ApiError) {
    if (error.kind === 'no-token' || error.status === 401) {
      return { message: 'Your session has expired. Sign in again to see the audit log.', action: 'sign-in' }
    }
    if (error.status === 403) {
      return { message: 'You do not have access to the audit log.', action: null }
    }
  }
  return { message: 'Could not load the audit log. Please try again.', action: 'retry' }
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleString('en-AU', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    timeZoneName: 'short',
  })
}

const PERIODS = Object.keys(PERIOD_LABELS) as Period[]

function byName(a: ManagedUser, b: ManagedUser): number {
  return (a.name ?? a.id).localeCompare(b.name ?? b.id)
}

/**
 * The real audit trail (GET /audit/events, docs/decisions/0019, 0035). Super
 * Admin only; the backend decides and audits refused reads, and applies every
 * filter in its query. Shows exactly what is stored, newest first; no mock
 * data, and nothing kept from an earlier load when a new one fails. Rows show
 * names and labels only: people from the user list, documents from the
 * document and deleted-document lists (all Super Admin only, read once), with
 * plain fallbacks when something cannot be named (auditTargets.ts), and
 * departments through formatDepartment. A row's details add only the event
 * id and the exact time; actor ids, target ids and stored action names stay
 * in the data and the API and are never shown.
 */
export function Audit() {
  const { getToken, signOut } = useAuth()
  const [filter, setFilter] = useState<AuditFilter>({})
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [period, setPeriod] = useState<Period>('any')
  const [custom, setCustom] = useState({ from: '', to: '' })
  const [periodProblem, setPeriodProblem] = useState<string | null>(null)
  // the lists that name actors and targets: undefined while loading, null
  // when they could not be read (auditTargets.ts). Read once per visit, not
  // per event
  const [people, setPeople] = useState<ManagedUser[] | null | undefined>(undefined)
  const [documents, setDocuments] = useState<Map<string, string> | null | undefined>(undefined)
  const [deletedDocuments, setDeletedDocuments] = useState<Map<string, string> | null | undefined>(undefined)

  useEffect(() => {
    let cancelled = false
    function settle<T>(request: Promise<T>, set: (value: T | null) => void) {
      request
        .then((value) => {
          if (!cancelled) set(value)
        })
        .catch(() => {
          if (!cancelled) set(null)
        })
    }
    settle(listUsers(getToken).then((users) => [...users].sort(byName)), setPeople)
    settle(listDocuments(getToken).then((docs) => new Map(docs.map((d) => [d.id, d.filename]))), setDocuments)
    settle(
      listDeletedDocuments(getToken).then((docs) => new Map(docs.map((d) => [d.id, d.filename]))),
      setDeletedDocuments
    )
    return () => {
      cancelled = true
    }
  }, [getToken])

  const lookups: AuditLookups = {
    users: people === undefined || people === null ? people : new Map(people.map((u) => [u.id, u.name])),
    documents,
    deletedDocuments,
  }
  const departments = [...new Set((people ?? []).map((u) => u.department))].sort()

  useEffect(() => {
    let cancelled = false
    listAuditEvents(getToken, filter)
      .then((events) => {
        if (!cancelled) setLoad({ kind: 'ready', events })
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoad({ kind: 'error', problem: describeAuditError(error) })
      })
    // a newer filter or retry replaces this request; its late answer is
    // ignored so it cannot overwrite the current one
    return () => {
      cancelled = true
    }
  }, [getToken, filter, attempt])

  function changeFilter(change: AuditFilter) {
    setLoad({ kind: 'loading' })
    setFilter((current) => ({ ...current, ...change }))
  }

  // the period becomes from/to when it is chosen, so "today" means the day
  // it was chosen; an unusable custom range is explained and not sent
  function choosePeriod(next: Period, nextCustom = custom) {
    setPeriod(next)
    setCustom(nextCustom)
    const result = periodRange(next, new Date(), nextCustom)
    if ('problem' in result) {
      setPeriodProblem(result.problem)
      return
    }
    setPeriodProblem(null)
    changeFilter({ from: result.range.from, to: result.range.to })
  }

  const filtered = Object.values(filter).some(Boolean)

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-xl font-semibold">Audit log</h2>
        <p className="mt-1 text-sm text-muted">
          Sensitive actions recorded by the backend, including refused ones. Entries cannot be
          edited or removed. The newest {MAX_AUDIT_EVENTS} matching events are shown.
        </p>
      </div>

      <div className="flex flex-wrap gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor="audit-outcome" className="text-sm font-semibold">Outcome</label>
          <select
            id="audit-outcome"
            value={filter.outcome ?? ''}
            onChange={(e) => changeFilter({ outcome: (e.target.value || undefined) as AuditOutcome | undefined })}
            className="min-h-11 rounded border border-line bg-white px-2 text-sm"
          >
            <option value="">All outcomes</option>
            <option value="success">Success</option>
            <option value="denied">Denied</option>
            <option value="failed">Failed</option>
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="audit-action" className="text-sm font-semibold">Action</label>
          <select
            id="audit-action"
            value={filter.action ?? ''}
            onChange={(e) => changeFilter({ action: e.target.value || undefined })}
            className="min-h-11 rounded border border-line bg-white px-2 text-sm"
          >
            <option value="">All actions</option>
            {Object.entries(ACTION_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="audit-period" className="text-sm font-semibold">Period</label>
          <select
            id="audit-period"
            value={period}
            onChange={(e) => choosePeriod(e.target.value as Period)}
            className="min-h-11 rounded border border-line bg-white px-2 text-sm"
          >
            {PERIODS.map((p) => <option key={p} value={p}>{PERIOD_LABELS[p]}</option>)}
          </select>
        </div>
        {period === 'custom' && (
          <>
            <div className="flex flex-col gap-1">
              <label htmlFor="audit-from" className="text-sm font-semibold">From</label>
              <input
                id="audit-from"
                type="date"
                value={custom.from}
                onChange={(e) => choosePeriod('custom', { ...custom, from: e.target.value })}
                className="min-h-11 rounded border border-line bg-white px-2 text-sm"
              />
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor="audit-to" className="text-sm font-semibold">To</label>
              <input
                id="audit-to"
                type="date"
                value={custom.to}
                onChange={(e) => choosePeriod('custom', { ...custom, to: e.target.value })}
                className="min-h-11 rounded border border-line bg-white px-2 text-sm"
              />
            </div>
          </>
        )}
        <div className="flex flex-col gap-1">
          <label htmlFor="audit-actor" className="text-sm font-semibold">Person</label>
          <select
            id="audit-actor"
            value={filter.actor ?? ''}
            onChange={(e) => changeFilter({ actor: e.target.value || undefined })}
            className="min-h-11 rounded border border-line bg-white px-2 text-sm"
          >
            <option value="">Everyone</option>
            {(people ?? []).map((u) => (
              <option key={u.id} value={u.id}>{u.name ?? u.email ?? 'Name not set'}</option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="audit-department" className="text-sm font-semibold">Department</label>
          <select
            id="audit-department"
            value={filter.department ?? ''}
            onChange={(e) => changeFilter({ department: e.target.value || undefined })}
            className="min-h-11 rounded border border-line bg-white px-2 text-sm"
          >
            <option value="">All departments</option>
            {departments.map((d) => <option key={d} value={d}>{formatDepartment(d)}</option>)}
          </select>
        </div>
      </div>

      {/* a new filter starts a new report: the previous outcome is cleared */}
      <ReportButton
        key={JSON.stringify(filter)}
        filter={filter}
        disabled={load.kind !== 'ready' || load.events.length === 0}
      />

      {periodProblem && <p role="alert" className="text-sm text-deny">{periodProblem}</p>}
      {filter.department && (
        <p className="text-xs text-muted">
          Only events that recorded a department are shown. Events from before departments were
          recorded, shown as “Not recorded”, never match a department.
        </p>
      )}

      {load.kind === 'loading' && <p className="text-sm text-muted">Loading audit log…</p>}

      {load.kind === 'error' && (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p className="text-sm text-deny">{load.problem.message}</p>
          {load.problem.action === 'retry' && (
            <Button
              variant="secondary"
              onClick={() => {
                setLoad({ kind: 'loading' })
                setAttempt((n) => n + 1)
              }}
            >
              Try again
            </Button>
          )}
          {load.problem.action === 'sign-in' && (
            <Button variant="secondary" onClick={signOut}>Sign in again</Button>
          )}
        </div>
      )}

      {load.kind === 'ready' && load.events.length === 0 && (
        <p className="text-sm text-muted">
          {filtered ? 'No events match those filters.' : 'No events have been recorded yet.'}
        </p>
      )}

      {load.kind === 'ready' && load.events.length > 0 && (
        <>
          <p className="text-xs text-muted" aria-live="polite">
            {load.events.length === MAX_AUDIT_EVENTS
              ? `Showing the newest ${MAX_AUDIT_EVENTS} events. Use the filters to narrow them down.`
              : `${load.events.length} ${load.events.length === 1 ? 'event' : 'events'}.`}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-line">
                  <th scope="col" className="py-2 pr-4 font-semibold">When</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Actor</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Department</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Action</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Outcome</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Target</th>
                  <th scope="col" className="py-2 font-semibold"><span className="sr-only">Details</span></th>
                </tr>
              </thead>
              <tbody>
                {load.events.map((e) => (
                  <tr key={e.id} className="border-b border-line align-top">
                    <td className="py-2 pr-4 whitespace-nowrap text-muted">
                      <time dateTime={e.occurredAt}>{formatTime(e.occurredAt)}</time>
                    </td>
                    <td className="py-2 pr-4">{describeActor(e.actorId, lookups)}</td>
                    <td className="py-2 pr-4 text-muted">
                      {e.department ? formatDepartment(e.department) : <span className="text-faint">Not recorded</span>}
                    </td>
                    <td className="py-2 pr-4">{actionLabel(e.action)}</td>
                    <td className="py-2 pr-4">
                      {e.outcome === 'denied' ? (
                        <span className="font-semibold text-deny">{OUTCOME_LABELS.denied}</span>
                      ) : e.outcome === 'failed' ? (
                        <span className="font-semibold text-warn">{OUTCOME_LABELS.failed}</span>
                      ) : (
                        <span className="text-muted">{OUTCOME_LABELS.success}</span>
                      )}
                    </td>
                    <td className="py-2 pr-4 text-muted">{describeTarget(e, lookups)}</td>
                    <td className="py-2">
                      <EventDetails event={e} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
