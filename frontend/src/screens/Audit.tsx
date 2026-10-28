import { useEffect, useState } from 'react'
import {
  MAX_AUDIT_EVENTS,
  listAuditEvents,
  type AuditEvent,
  type AuditFilter,
  type AuditOutcome,
} from '../api/audit'
import { ApiError } from '../api/http'
import { useAuth } from '../auth/useAuth'
import { Button } from '../components/Button'
import type { LoadProblem } from './documentDisplay'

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

/**
 * The real audit trail (GET /audit/events, docs/decisions/0019). Super Admin
 * only; the backend decides and audits refused reads. Shows exactly what is
 * stored, newest first; no mock data, and nothing kept from an earlier load
 * when a new one fails.
 */
export function Audit() {
  const { getToken, signOut } = useAuth()
  const [filter, setFilter] = useState<AuditFilter>({})
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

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
      </div>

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
          {filter.action || filter.outcome ? 'No events match those filters.' : 'No events have been recorded yet.'}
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
                  <th scope="col" className="py-2 pr-4 font-semibold">Action</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Outcome</th>
                  <th scope="col" className="py-2 font-semibold">Target</th>
                </tr>
              </thead>
              <tbody>
                {load.events.map((e) => (
                  <tr key={e.id} className="border-b border-line align-top">
                    <td className="py-2 pr-4 whitespace-nowrap text-muted">
                      <time dateTime={e.occurredAt}>{formatTime(e.occurredAt)}</time>
                    </td>
                    <td className="py-2 pr-4 font-mono text-xs break-all">{e.actorId}</td>
                    <td className="py-2 pr-4">
                      {ACTION_LABELS[e.action] ?? e.action}
                      {ACTION_LABELS[e.action] && (
                        <span className="block font-mono text-xs text-faint">{e.action}</span>
                      )}
                    </td>
                    <td className="py-2 pr-4">
                      {e.outcome === 'denied' ? (
                        <span className="font-semibold text-deny">{OUTCOME_LABELS.denied}</span>
                      ) : e.outcome === 'failed' ? (
                        <span className="font-semibold text-warn">{OUTCOME_LABELS.failed}</span>
                      ) : (
                        <span className="text-muted">{OUTCOME_LABELS.success}</span>
                      )}
                    </td>
                    <td className="py-2 font-mono text-xs break-all text-muted">{e.targetId ?? '—'}</td>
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
