import { useEffect, useState } from 'react'
import { Check, X } from 'lucide-react'
import {
  listDocuments,
  reviewDocument,
  type DocumentSummary,
  type ReviewDecision,
} from '../api/documents'
import { knowledgeStatus, reindexDocument, type KnowledgeStatus } from '../api/knowledge'
import { useAuth } from '../auth/useAuth'
import { Button } from '../components/Button'
import { UploadForm } from '../components/UploadForm'
import { DocumentLifecycleActions } from '../components/DocumentLifecycleActions'
import { DeletionAdmin } from '../components/DeletionAdmin'
import { MyDeletionRequests } from '../components/MyDeletionRequests'
import {
  STATUS_LABELS,
  describeIndex,
  describeLoadError,
  describeReviewError,
  formatDate,
  formatSize,
  type LoadProblem,
  formatDepartment,
} from './documentDisplay'

/**
 * Loading, loaded or failed: never more than one at a time, so a failed
 * reload can never leave earlier documents on screen as if they were current.
 */
type Load =
  | { kind: 'loading' }
  | { kind: 'ready'; documents: DocumentSummary[] }
  | { kind: 'error'; problem: LoadProblem }

/** The result of the last approval or rejection, shown above the list. */
type Notice =
  | { kind: 'done'; message: string }
  | { kind: 'failed'; problem: LoadProblem }

const STATUS_STYLES: Record<DocumentSummary['status'], string> = {
  pending_approval: 'text-warn',
  approved: 'text-muted',
  rejected: 'text-deny',
}

export function Documents() {
  // the backend decides which documents this person may see, from the Clerk
  // token alone; role and department are never sent
  const { user, getToken, signOut } = useAuth()
  // uploading is offered to the roles that may upload; the backend still
  // checks every upload
  const canUpload = user?.role === 'super_admin' || user?.role === 'manager'
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [selected, setSelected] = useState<DocumentSummary | null>(null)
  // approving and rejecting are offered to Super Admins for pending
  // documents; the backend checks the role and the status again
  const isSuperAdmin = user?.role === 'super_admin'
  const [reviewing, setReviewing] = useState<ReviewDecision | null>(null)
  const [confirmReject, setConfirmReject] = useState(false)
  const [reviewError, setReviewError] = useState<LoadProblem | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  // the deletion panels load only when opened, so the list stays fast
  const [showDeletions, setShowDeletions] = useState(false)
  const isManager = user?.role === 'manager'
  // whether approved documents are available to the Copilot; when it cannot
  // be loaded the list still shows, just without this column of information
  const [index, setIndex] = useState<KnowledgeStatus | null>(null)
  const [reindexing, setReindexing] = useState(false)
  const [reindexError, setReindexError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    listDocuments(getToken)
      .then((documents) => {
        if (!cancelled) setLoad({ kind: 'ready', documents })
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoad({ kind: 'error', problem: describeLoadError(error) })
      })
    knowledgeStatus(getToken)
      .then((status) => {
        if (!cancelled) setIndex(status)
      })
      .catch(() => {
        if (!cancelled) setIndex(null)
      })
    return () => {
      cancelled = true
    }
  }, [getToken, attempt])

  // Super Admin only; the backend checks the role again and audits it
  async function reindex(document: DocumentSummary) {
    if (reindexing) return
    setReindexing(true)
    setReindexError(null)
    try {
      await reindexDocument(getToken, document.id)
      setSelected(null)
      setNotice({ kind: 'done', message: `“${document.filename}” will be prepared for the Copilot again.` })
      setAttempt((n) => n + 1)
    } catch {
      setReindexError('The document could not be queued again. Please try again.')
    } finally {
      setReindexing(false)
    }
  }

  function open(document: DocumentSummary) {
    setSelected(document)
    setConfirmReject(false)
    setReviewError(null)
    setReindexError(null)
  }

  function close() {
    if (reviewing) return
    setSelected(null)
  }

  async function review(document: DocumentSummary, decision: ReviewDecision) {
    // the buttons are disabled while a decision is sent; React applies that
    // before the next click, so a double click sends one request
    if (reviewing) return
    setReviewing(decision)
    setReviewError(null)
    try {
      const reviewed = await reviewDocument(getToken, document.id, decision)
      setSelected(null)
      setNotice({
        kind: 'done',
        message: `${decision === 'approve' ? 'Approved' : 'Rejected'} “${reviewed.filename}”.`,
      })
      setAttempt((n) => n + 1)
    } catch (error: unknown) {
      const problem = describeReviewError(error)
      if (problem.reload) {
        // the document changed or disappeared meanwhile: show the fresh list
        setSelected(null)
        setNotice({ kind: 'failed', problem })
        setAttempt((n) => n + 1)
      } else {
        setReviewError(problem)
      }
    } finally {
      setReviewing(null)
      setConfirmReject(false)
    }
  }

  function retry() {
    setLoad({ kind: 'loading' })
    setAttempt((n) => n + 1)
  }

  return (
    <div className="flex flex-col gap-6">
      {canUpload && <UploadForm onUploaded={() => setAttempt((n) => n + 1)} />}

      <div>
        <h2 className="text-xl font-semibold">Knowledge base</h2>

        {notice?.kind === 'done' && (
          <p role="status" className="mt-3 flex items-center gap-2 text-sm text-ok">
            <Check size={16} aria-hidden="true" className="shrink-0" />
            {notice.message}
          </p>
        )}
        {notice?.kind === 'failed' && (
          <p role="alert" className="mt-3 text-sm text-deny">{notice.problem.message}</p>
        )}

        {load.kind === 'loading' && (
          <p className="mt-4 text-sm text-muted">Loading documents…</p>
        )}

        {load.kind === 'error' && (
          <div role="alert" className="mt-4">
            <p className="text-sm text-deny">{load.problem.message}</p>
            {load.problem.action === 'retry' && (
              <Button variant="secondary" onClick={retry}>Try again</Button>
            )}
            {load.problem.action === 'sign-in' && (
              <Button variant="secondary" onClick={signOut}>Sign in again</Button>
            )}
          </div>
        )}

        {load.kind === 'ready' && load.documents.length === 0 && (
          <p className="mt-4 text-sm text-muted">No documents are available to you yet.</p>
        )}

        {load.kind === 'ready' && load.documents.length > 0 && (
          <table className="mt-4 w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className="py-2 pr-4 font-semibold">File</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Department</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Status</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Size</th>
                <th scope="col" className="py-2 font-semibold">Uploaded</th>
              </tr>
            </thead>
            <tbody>
              {load.documents.map((d) => (
                <tr key={d.id} className="border-b border-line">
                  <td className="py-2 pr-4">
                    <button
                      type="button"
                      onClick={() => open(d)}
                      className="text-left text-brand underline"
                    >
                      {d.filename}
                      <span className="sr-only"> — view details</span>
                    </button>
                  </td>
                  <td className="py-2 pr-4 text-muted">{formatDepartment(d.owningDepartment)}</td>
                  <td className={`py-2 pr-4 ${STATUS_STYLES[d.status]}`}>
                    {STATUS_LABELS[d.status]}
                    {d.deletionRequest && (
                      <span className="ml-2 text-xs font-semibold text-warn">Deletion requested</span>
                    )}
                    {d.status === 'approved' && index && (
                      <span className="block text-xs text-faint">
                        {describeIndex(index.documents.get(d.id), index.providerConfigured)}
                      </span>
                    )}
                    {isSuperAdmin && d.status === 'pending_approval' && (
                      <button
                        type="button"
                        onClick={() => open(d)}
                        aria-label={`Review ${d.filename}`}
                        className="ml-3 rounded-md border border-line px-2 py-1 text-xs font-semibold text-ink hover:bg-paper"
                      >
                        Review
                      </button>
                    )}
                  </td>
                  <td className="py-2 pr-4 text-muted">{formatSize(d.sizeBytes)}</td>
                  <td className="py-2 text-muted">{formatDate(d.uploadedAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {(isSuperAdmin || isManager) && (
        <div>
          <Button variant="secondary" onClick={() => setShowDeletions((open) => !open)}>
            {showDeletions
              ? 'Hide deletions'
              : isSuperAdmin ? 'Deletion requests and deleted documents' : 'My deletion requests'}
          </Button>
          {showDeletions && (
            <div className="mt-3">
              {isSuperAdmin ? (
                <DeletionAdmin onChanged={() => setAttempt((n) => n + 1)} />
              ) : (
                <MyDeletionRequests refresh={attempt} />
              )}
            </div>
          )}
        </div>
      )}

      {selected && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="doc-title"
          className="fixed inset-0 flex items-center justify-center bg-ink/40 p-4"
        >
          <div className="w-full max-w-md rounded-md border border-line bg-white p-5">
            <h3 id="doc-title" className="font-semibold">{selected.filename}</h3>

            <dl className="mt-3 flex flex-col gap-2 text-sm">
              <Detail label="Department">{formatDepartment(selected.owningDepartment)}</Detail>
              <Detail label="Status">{STATUS_LABELS[selected.status]}</Detail>
              <Detail label="Type">{selected.contentType}</Detail>
              <Detail label="Size">{formatSize(selected.sizeBytes)}</Detail>
              <Detail label="Uploaded">{formatDate(selected.uploadedAt)}</Detail>
              {selected.reviewedAt && (
                <Detail label="Reviewed">{formatDate(selected.reviewedAt)}</Detail>
              )}
              {selected.status === 'approved' && index && (
                <Detail label="Copilot">
                  {describeIndex(index.documents.get(selected.id), index.providerConfigured)}
                </Detail>
              )}
            </dl>

            {isSuperAdmin && selected.status === 'approved' && index && (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Button variant="secondary" onClick={() => reindex(selected)} disabled={reindexing}>
                  {reindexing ? 'Queuing…' : 'Prepare for the Copilot again'}
                </Button>
                {reindexError && <p role="alert" className="text-sm text-deny">{reindexError}</p>}
              </div>
            )}

            {isSuperAdmin && selected.status === 'pending_approval' && (
              <section aria-labelledby="review-title" className="mt-4 border-t border-line pt-4">
                <h4 id="review-title" className="text-sm font-semibold">Review</h4>
                <p className="mt-1 text-sm text-muted">
                  Approving makes the document available under the access rules the uploader
                  proposed. Rejection is final.
                </p>
                {confirmReject ? (
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <p className="w-full text-sm font-semibold text-deny">
                      Reject “{selected.filename}”? This cannot be undone.
                    </p>
                    <button
                      type="button"
                      onClick={() => review(selected, 'reject')}
                      disabled={reviewing !== null}
                      className="inline-flex min-h-11 items-center gap-2 rounded-md bg-deny px-4 text-sm font-semibold text-white hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {reviewing === 'reject' ? 'Rejecting…' : 'Confirm rejection'}
                    </button>
                    <Button variant="secondary" onClick={() => setConfirmReject(false)} disabled={reviewing !== null}>
                      Cancel
                    </Button>
                  </div>
                ) : (
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button onClick={() => review(selected, 'approve')} disabled={reviewing !== null}>
                      <Check size={16} aria-hidden="true" />
                      {reviewing === 'approve' ? 'Approving…' : 'Approve'}
                    </Button>
                    <Button variant="secondary" onClick={() => setConfirmReject(true)} disabled={reviewing !== null}>
                      <X size={16} aria-hidden="true" />
                      Reject
                    </Button>
                  </div>
                )}
                {reviewError && (
                  <div role="alert" className="mt-3 flex flex-wrap items-center gap-3">
                    <p className="text-sm text-deny">{reviewError.message}</p>
                    {reviewError.action === 'sign-in' && (
                      <Button variant="secondary" onClick={signOut}>Sign in again</Button>
                    )}
                  </div>
                )}
              </section>
            )}

            <DocumentLifecycleActions
              document={selected}
              onChanged={(message) => {
                setSelected(null)
                setNotice({ kind: 'done', message })
                setAttempt((n) => n + 1)
              }}
            />

            <button
              type="button"
              onClick={close}
              disabled={reviewing !== null}
              className="mt-4 rounded-md border border-line px-4 py-2 text-sm font-semibold hover:bg-paper disabled:cursor-not-allowed disabled:opacity-60"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-faint">{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}
