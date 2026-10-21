import { useEffect, useState } from 'react'
import { listDocuments, type DocumentSummary } from '../api/documents'
import { useAuth } from '../auth/useAuth'
import { Button } from '../components/Button'
import {
  STATUS_LABELS,
  describeLoadError,
  formatDate,
  formatSize,
  type LoadProblem,
} from './documentDisplay'

/**
 * Loading, loaded or failed: never more than one at a time, so a failed
 * reload can never leave earlier documents on screen as if they were current.
 */
type Load =
  | { kind: 'loading' }
  | { kind: 'ready'; documents: DocumentSummary[] }
  | { kind: 'error'; problem: LoadProblem }

const STATUS_STYLES: Record<DocumentSummary['status'], string> = {
  pending_approval: 'text-warn',
  approved: 'text-muted',
  rejected: 'text-deny',
}

export function Documents() {
  // the backend decides which documents this person may see, from the Clerk
  // token alone; role and department are never sent
  const { getToken, signOut } = useAuth()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [selected, setSelected] = useState<DocumentSummary | null>(null)

  useEffect(() => {
    let cancelled = false
    listDocuments(getToken)
      .then((documents) => {
        if (!cancelled) setLoad({ kind: 'ready', documents })
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoad({ kind: 'error', problem: describeLoadError(error) })
      })
    return () => {
      cancelled = true
    }
  }, [getToken, attempt])

  function retry() {
    setLoad({ kind: 'loading' })
    setAttempt((n) => n + 1)
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h2 className="text-xl font-semibold">Knowledge base</h2>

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
                      onClick={() => setSelected(d)}
                      className="text-left text-brand underline"
                    >
                      {d.filename}
                      <span className="sr-only"> — view details</span>
                    </button>
                  </td>
                  <td className="py-2 pr-4 text-muted">{d.owningDepartment}</td>
                  <td className={`py-2 pr-4 ${STATUS_STYLES[d.status]}`}>{STATUS_LABELS[d.status]}</td>
                  <td className="py-2 pr-4 text-muted">{formatSize(d.sizeBytes)}</td>
                  <td className="py-2 text-muted">{formatDate(d.uploadedAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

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
              <Detail label="Department">{selected.owningDepartment}</Detail>
              <Detail label="Status">{STATUS_LABELS[selected.status]}</Detail>
              <Detail label="Type">{selected.contentType}</Detail>
              <Detail label="Size">{formatSize(selected.sizeBytes)}</Detail>
              <Detail label="Uploaded">{formatDate(selected.uploadedAt)}</Detail>
              {selected.reviewedAt && (
                <Detail label="Reviewed">{formatDate(selected.reviewedAt)}</Detail>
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

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-faint">{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}
