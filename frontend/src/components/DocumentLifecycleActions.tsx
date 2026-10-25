import { useState } from 'react'
import { Download, Trash2 } from 'lucide-react'
import type { DocumentSummary } from '../api/documents'
import {
  cancelDeletionRequest,
  deleteDocument,
  downloadDocument,
  requestDeletion,
} from '../api/deletion'
import { useAuth } from '../auth/useAuth'
import { Button } from './Button'
import { describeDeletionError, type LoadProblem } from '../screens/documentDisplay'

type Mode = 'idle' | 'delete' | 'request'

/**
 * The actions on one document in its details dialog (docs/decisions/0020):
 * download for anyone who sees it; soft delete with a reason for Super
 * Admins; request or cancel deletion for Managers of the owning department.
 * Visibility here is a convenience: the backend authorizes every call.
 */
export function DocumentLifecycleActions({
  document,
  onChanged,
}: {
  document: DocumentSummary
  onChanged: (message: string) => void
}) {
  const { user, getToken, signOut } = useAuth()
  const [mode, setMode] = useState<Mode>('idle')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<LoadProblem | null>(null)

  const isSuperAdmin = user?.role === 'super_admin'
  const ownDepartmentManager =
    user?.role === 'manager' && user.department.trim().toLowerCase() === document.owningDepartment
  const myRequest = document.deletionRequest?.mine ? document.deletionRequest : undefined

  async function run(action: () => Promise<string>, fallback: string) {
    if (busy) return
    setBusy(true)
    setProblem(null)
    try {
      const message = await action()
      setMode('idle')
      setReason('')
      onChanged(message)
    } catch (error: unknown) {
      setProblem(describeDeletionError(error, fallback))
    } finally {
      setBusy(false)
    }
  }

  async function download() {
    if (busy) return
    setBusy(true)
    setProblem(null)
    try {
      const blob = await downloadDocument(getToken, document.id)
      const url = URL.createObjectURL(blob)
      const link = window.document.createElement('a')
      link.href = url
      link.download = document.filename
      link.click()
      URL.revokeObjectURL(url)
    } catch (error: unknown) {
      setProblem(describeDeletionError(error, 'The file could not be downloaded.'))
    } finally {
      setBusy(false)
    }
  }

  const trimmed = reason.trim()

  return (
    <section aria-label="Document actions" className="mt-4 flex flex-col gap-3 border-t border-line pt-4">
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={download} disabled={busy}>
          <Download size={16} aria-hidden="true" />
          Download
        </Button>
        {isSuperAdmin && mode === 'idle' && (
          <Button variant="secondary" onClick={() => setMode('delete')} disabled={busy}>
            <Trash2 size={16} aria-hidden="true" />
            Delete document
          </Button>
        )}
        {ownDepartmentManager && !document.deletionRequest && mode === 'idle' && (
          <Button variant="secondary" onClick={() => setMode('request')} disabled={busy}>
            Request deletion
          </Button>
        )}
        {ownDepartmentManager && myRequest && (
          <Button
            variant="secondary"
            disabled={busy}
            onClick={() => run(async () => {
              await cancelDeletionRequest(getToken, myRequest.id)
              return `Cancelled the deletion request for “${document.filename}”.`
            }, 'The request could not be cancelled.')}
          >
            Cancel deletion request
          </Button>
        )}
      </div>

      {document.deletionRequest && (
        <p className="text-sm text-warn">
          Deletion requested{document.deletionRequest.mine ? ' by you' : ''}. The document stays
          available until a Super Admin decides.
        </p>
      )}

      {mode !== 'idle' && (
        <div className="flex flex-col gap-2">
          <label className="flex flex-col gap-1 text-sm font-semibold text-ink">
            {mode === 'delete' ? 'Reason for deleting' : 'Reason for the request'}
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              maxLength={500}
              rows={3}
              className="rounded border border-line px-3 py-2 text-sm font-normal"
            />
          </label>
          <p className="text-xs text-muted">
            {mode === 'delete'
              ? 'The document disappears at once for everyone. It can be restored until it is permanently deleted.'
              : 'A Super Admin reviews your request. The document stays available until then.'}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              disabled={busy || trimmed === ''}
              onClick={() => run(async () => {
                if (mode === 'delete') {
                  await deleteDocument(getToken, document.id, trimmed)
                  return `Deleted “${document.filename}”. It can be restored from Deleted documents.`
                }
                await requestDeletion(getToken, document.id, trimmed)
                return `Requested deletion of “${document.filename}”.`
              }, mode === 'delete' ? 'The document could not be deleted.' : 'The request could not be sent.')}
            >
              {busy ? 'Sending…' : mode === 'delete' ? 'Confirm deletion' : 'Send request'}
            </Button>
            <Button variant="secondary" onClick={() => { setMode('idle'); setReason('') }} disabled={busy}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      {problem && (
        <div role="alert" className="flex flex-wrap items-center gap-2">
          <p className="text-sm text-deny">{problem.message}</p>
          {problem.action === 'sign-in' && <Button variant="secondary" onClick={signOut}>Sign in again</Button>}
        </div>
      )}
    </section>
  )
}
