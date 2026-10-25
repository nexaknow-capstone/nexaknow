import { useEffect, useState } from 'react'
import {
  approveDeletionRequest,
  listDeletedDocuments,
  listDeletionRequests,
  purgeDocument,
  rejectDeletionRequest,
  restoreDocument,
  type DeletedDocument,
  type DeletionRequestItem,
} from '../api/deletion'
import { useAuth } from '../auth/useAuth'
import { Button } from './Button'
import {
  PURGE_ERROR_LABELS,
  describeDeletionError,
  formatDateTime,
  type LoadProblem,
} from '../screens/documentDisplay'

type Load =
  | { kind: 'loading' }
  | { kind: 'ready'; requests: DeletionRequestItem[]; deleted: DeletedDocument[] }
  | { kind: 'error'; problem: LoadProblem }

const STATE_LABELS: Record<DeletedDocument['purgeState'], string> = {
  scheduled: 'Scheduled',
  in_progress: 'Permanent deletion in progress',
  failed: 'Permanent deletion failed — will retry',
}

/**
 * The Super Admin's deletion workspace (docs/decisions/0020): pending
 * Manager requests with their reasons, and soft-deleted documents with
 * their purge state, attempts, a safe error summary and the next daily run.
 * Success is shown only after the backend confirms; a permanent deletion is
 * reported as done only once the backend verified it.
 */
export function DeletionAdmin({ onChanged }: { onChanged: () => void }) {
  const { getToken, signOut } = useAuth()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [message, setMessage] = useState<string | null>(null)
  const [problem, setProblem] = useState<LoadProblem | null>(null)
  const [busy, setBusy] = useState(false)
  const [purging, setPurging] = useState<string | null>(null)
  const [reason, setReason] = useState('')

  useEffect(() => {
    let cancelled = false
    Promise.all([listDeletionRequests(getToken), listDeletedDocuments(getToken)])
      .then(([requests, deleted]) => {
        if (!cancelled) setLoad({ kind: 'ready', requests, deleted })
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoad({ kind: 'error', problem: describeDeletionError(error, 'Could not load deletions.') })
      })
    return () => {
      cancelled = true
    }
  }, [getToken, attempt])

  async function act(action: () => Promise<string>, fallback: string) {
    if (busy) return
    setBusy(true)
    setProblem(null)
    setMessage(null)
    try {
      setMessage(await action())
      setPurging(null)
      setReason('')
    } catch (error: unknown) {
      setProblem(describeDeletionError(error, fallback))
    } finally {
      setBusy(false)
      setAttempt((n) => n + 1)
      onChanged()
    }
  }

  return (
    <section aria-labelledby="deletions-title" className="flex flex-col gap-4 rounded-md border border-line bg-white p-5">
      <h2 id="deletions-title" className="text-lg font-semibold">Deletion requests and deleted documents</h2>

      {message && <p role="status" className="text-sm text-ok">{message}</p>}
      {problem && (
        <div role="alert" className="flex flex-wrap items-center gap-2">
          <p className="text-sm text-deny">{problem.message}</p>
          {problem.action === 'sign-in' && <Button variant="secondary" onClick={signOut}>Sign in again</Button>}
        </div>
      )}

      {load.kind === 'loading' && <p className="text-sm text-muted">Loading…</p>}
      {load.kind === 'error' && <p role="alert" className="text-sm text-deny">{load.problem.message}</p>}

      {load.kind === 'ready' && (
        <>
          <div>
            <h3 className="font-semibold">Pending requests</h3>
            {load.requests.length === 0 ? (
              <p className="mt-1 text-sm text-muted">No pending deletion requests.</p>
            ) : (
              <ul className="mt-2 flex flex-col gap-2">
                {load.requests.map((r) => (
                  <li key={r.id} className="rounded-md border border-line p-3 text-sm">
                    <p className="font-semibold">{r.filename ?? 'Document'}</p>
                    <p className="text-muted">Requested {formatDateTime(r.requestedAt)} by <span className="font-mono text-xs">{r.requestedBy}</span></p>
                    <p className="mt-1">Reason: {r.reason}</p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <Button disabled={busy} onClick={() => act(async () => {
                        await approveDeletionRequest(getToken, r.id)
                        return `Deleted “${r.filename ?? 'the document'}” as requested.`
                      }, 'The request could not be approved.')}>
                        Approve deletion
                      </Button>
                      <Button variant="secondary" disabled={busy} onClick={() => act(async () => {
                        await rejectDeletionRequest(getToken, r.id)
                        return 'Request rejected. The document is unchanged.'
                      }, 'The request could not be rejected.')}>
                        Reject request
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <h3 className="font-semibold">Deleted documents</h3>
            {load.deleted.length === 0 ? (
              <p className="mt-1 text-sm text-muted">No deleted documents.</p>
            ) : (
              <ul className="mt-2 flex flex-col gap-2">
                {load.deleted.map((d) => (
                  <li key={d.id} className="rounded-md border border-line p-3 text-sm">
                    <p className="font-semibold">{d.filename}</p>
                    <dl className="mt-1 grid grid-cols-1 gap-x-4 gap-y-1 text-muted sm:grid-cols-2">
                      <div><dt className="inline">Deleted: </dt><dd className="inline">{formatDateTime(d.deletedAt)}</dd></div>
                      <div><dt className="inline">Scheduled permanent deletion: </dt><dd className="inline">{formatDateTime(d.purgeAfter)}</dd></div>
                      <div><dt className="inline">State: </dt><dd className="inline">{STATE_LABELS[d.purgeState]}</dd></div>
                      {d.purgeAttempts > 0 && (
                        <div><dt className="inline">Attempts: </dt><dd className="inline">{d.purgeAttempts}, last {formatDateTime(d.lastPurgeAttemptAt)}</dd></div>
                      )}
                      {d.lastPurgeError && (
                        <div><dt className="inline">Last error: </dt><dd className="inline">{PURGE_ERROR_LABELS[d.lastPurgeError] ?? 'Unknown error'}</dd></div>
                      )}
                      {d.purgeState !== 'scheduled' && (
                        <div><dt className="inline">Next retry: </dt><dd className="inline">{formatDateTime(d.nextPurgeRunAt)}</dd></div>
                      )}
                    </dl>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {d.purgeState === 'scheduled' && (
                        <Button variant="secondary" disabled={busy} onClick={() => act(async () => {
                          await restoreDocument(getToken, d.id)
                          return `Restored “${d.filename}” with its original status and access rules.`
                        }, 'The document could not be restored.')}>
                          Restore
                        </Button>
                      )}
                      {d.purgeState === 'scheduled' && !d.purgeRequestedAt && purging !== d.id && (
                        <Button variant="secondary" disabled={busy} onClick={() => { setPurging(d.id); setReason('') }}>
                          Delete permanently now
                        </Button>
                      )}
                    </div>
                    {purging === d.id && (
                      <div className="mt-2 flex flex-col gap-2">
                        <label className="flex flex-col gap-1 font-semibold text-ink">
                          Reason for deleting permanently now
                          <textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} rows={2}
                            className="rounded border border-line px-3 py-2 font-normal" />
                        </label>
                        <p className="text-xs text-deny">This cannot be undone. The file and its record are removed.</p>
                        <div className="flex flex-wrap gap-2">
                          <Button disabled={busy || reason.trim() === ''} onClick={() => act(async () => {
                            const outcome = await purgeDocument(getToken, d.id, reason.trim())
                            return outcome === 'purged'
                              ? `“${d.filename}” was permanently deleted.`
                              : `Permanent deletion of “${d.filename}” did not complete. It will be retried at the next daily run.`
                          }, 'The permanent deletion could not be started.')}>
                            {busy ? 'Deleting…' : 'Confirm permanent deletion'}
                          </Button>
                          <Button variant="secondary" disabled={busy} onClick={() => setPurging(null)}>Cancel</Button>
                        </div>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </section>
  )
}
