import { useCallback, useEffect, useState } from 'react'
import { mockApi, ApiError } from '../api/mock'
import type { Document } from '../api/types'
import { useAuth } from '../auth/useAuth'
import { UploadForm } from '../components/UploadForm'
import { Button } from '../components/Button'

type View = 'active' | 'deleted'

function formatDate(iso?: string) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('en-AU', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

export function Documents() {
  const { user } = useAuth()
  const [view, setView] = useState<View>('active')
  const [documents, setDocuments] = useState<Document[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [confirming, setConfirming] = useState<Document | null>(null)
  const [selected, setSelected] = useState<Document | null>(null)

  const asker = {
    role: user?.role ?? 'employee',
    department: user?.department ?? '',
    name: user?.name,
  }

  const canManage = user?.role !== 'employee'
  const canPurge = user?.role === 'super_admin'

  const load = useCallback(() => {
    const request =
      view === 'active'
        ? mockApi.listDocuments(asker)
        : mockApi.listDeletedDocuments(asker)

    request
      .then((docs) => {
        setError(null)
        setDocuments(docs)
        setLoading(false)
      })
      .catch((err) => {
        setError(
          err instanceof ApiError && err.status === 403
            ? 'You do not have permission to view this.'
            : 'Could not load documents. Please try again.'
        )
        setDocuments([])
        setLoading(false)
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, view])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!documents.some((d) => d.status === 'processing')) return
    const timer = setInterval(load, 2000)
    return () => clearInterval(timer)
  }, [documents, load])

  async function remove(doc: Document) {
    setConfirming(null)
    await mockApi.deleteDocument(doc.id, asker)
    load()
  }

  async function restore(doc: Document) {
    await mockApi.restoreDocument(doc.id, asker)
    load()
  }

  async function purge(doc: Document) {
    await mockApi.purgeDocument(doc.id, asker)
    load()
  }

  return (
    <div className="flex flex-col gap-6">
      {view === 'active' && <UploadForm onUploaded={load} />}

      <div>
        <h2 className="text-xl font-semibold">Knowledge base</h2>

        <div role="tablist" aria-label="Document views" className="mt-3 flex gap-2">
          <Button
            variant={view === 'active' ? 'primary' : 'secondary'}
            onClick={() => { setLoading(true); setView('active') }}
          >
            Active
          </Button>
          {canManage && (
            <Button
              variant={view === 'deleted' ? 'primary' : 'secondary'}
              onClick={() => { setLoading(true); setView('deleted') }}
            >
              Recycle bin
            </Button>
          )}
        </div>

        {loading && <p className="mt-4 text-sm text-muted">Loading documents…</p>}
        {error && <p className="mt-4 text-sm text-deny">{error}</p>}

        {!loading && !error && documents.length === 0 && (
          <p className="mt-4 text-sm text-muted">
            {view === 'active'
              ? 'No documents yet. Upload one to get started.'
              : 'Nothing in the recycle bin.'}
          </p>
        )}

        {!loading && !error && documents.length > 0 && (
          <table className="mt-4 w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className="py-2 pr-4 font-semibold">Name</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Department</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Sensitivity</th>
                {view === 'active' ? (
                  <th scope="col" className="py-2 pr-4 font-semibold">Status</th>
                ) : (
                  <>
                    <th scope="col" className="py-2 pr-4 font-semibold">Deleted by</th>
                    <th scope="col" className="py-2 pr-4 font-semibold">Deleted</th>
                    <th scope="col" className="py-2 pr-4 font-semibold">Deletes permanently</th>
                  </>
                )}
                {canManage && (
                  <th scope="col" className="py-2 font-semibold">Actions</th>
                )}
              </tr>
            </thead>
            <tbody>
              {documents.map((d) => (
                <tr key={d.id} className="border-b border-line">
                  <td className="py-2 pr-4">
                    <button
                      type="button"
                      onClick={() => setSelected(d)}
                      className="text-left text-brand underline"
                    >
                      {d.name}
                      <span className="sr-only"> — view details</span>
                    </button>
                  </td>
                  <td className="py-2 pr-4 text-muted">{d.department}</td>
                  <td className="py-2 pr-4 capitalize text-muted">{d.sensitivity}</td>

                  {view === 'active' ? (
                    <td className="py-2 pr-4">
                      {d.status === 'processing' ? (
                        <span className="text-warn">Processing…</span>
                      ) : d.status === 'failed' ? (
                        <span className="text-deny">Failed</span>
                      ) : (
                        <span className="text-muted">Indexed</span>
                      )}
                    </td>
                  ) : (
                    <>
                      <td className="py-2 pr-4 text-muted">{d.deletedBy}</td>
                      <td className="py-2 pr-4 text-muted">{formatDate(d.deletedAt)}</td>
                      <td className="py-2 pr-4 text-muted">{formatDate(d.purgeAt)}</td>
                    </>
                  )}

                  {canManage && (
                  <td className="py-2">
                    {view === 'active'
                      ? canManage && (
                          <button
                            type="button"
                            onClick={() => setConfirming(d)}
                            className="text-sm text-deny underline"
                          >
                            Delete
                            <span className="sr-only"> {d.name}</span>
                          </button>
                        )
                      : (
                        <span className="flex gap-3">
                          <button
                            type="button"
                            onClick={() => restore(d)}
                            className="text-sm text-brand underline"
                          >
                            Restore
                            <span className="sr-only"> {d.name}</span>
                          </button>
                          {canPurge && (
                            <button
                              type="button"
                              onClick={() => purge(d)}
                              className="text-sm text-deny underline"
                            >
                              Delete permanently
                              <span className="sr-only"> {d.name}</span>
                            </button>
                          )}
                        </span>
                      )}
                  </td>
                  )}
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
            <h3 id="doc-title" className="font-semibold">{selected.name}</h3>

            <dl className="mt-3 flex flex-col gap-2 text-sm">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Department</dt>
                <dd>{selected.department}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Sensitivity</dt>
                <dd className="capitalize">{selected.sensitivity}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Status</dt>
                <dd className="capitalize">{selected.status}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Uploaded by</dt>
                <dd>{selected.uploadedBy ?? 'Unknown'}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Uploaded</dt>
                <dd>{formatDate(selected.uploadedAt)}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wide text-faint">Cited in Copilot answers</dt>
                <dd>
                  {selected.citationCount === undefined ? (
                    <span className="text-muted">Not yet available</span>
                  ) : (
                    selected.citationCount
                  )}
                </dd>
              </div>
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

      {confirming && (
        <div
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="confirm-title"
          className="fixed inset-0 flex items-center justify-center bg-ink/40 p-4"
        >
          <div className="w-full max-w-md rounded-md border border-line bg-white p-5">
            <h3 id="confirm-title" className="font-semibold">
              Delete {confirming.name}?
            </h3>
            <p className="mt-2 text-sm text-muted">
              It moves to the recycle bin and stops appearing in Copilot answers
              straight away. It can be restored until it is permanently removed;
              the retention period is set by your administrator.
            </p>
            <div className="mt-4 flex gap-2">
              <Button onClick={() => remove(confirming)}>Delete</Button>
              <Button variant="secondary" onClick={() => setConfirming(null)}>
                Cancel
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
