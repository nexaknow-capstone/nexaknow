import { useCallback, useEffect, useState } from 'react'
import { mockApi } from '../api/mock'
import type { Document } from '../api/types'
import { useAuth } from '../auth/useAuth'
import { UploadForm } from '../components/UploadForm'

export function Documents() {
  const { user } = useAuth()
  const [documents, setDocuments] = useState<Document[]>([])
  const [loading, setLoading] = useState(true)

  const load = useCallback(() => {
    mockApi
      .listDocuments({
        role: user?.role ?? 'employee',
        department: user?.department ?? '',
      })
      .then((docs) => {
        setDocuments(docs)
        setLoading(false)
      })
  }, [user])

  useEffect(() => {
    load()
  }, [load])

  // Poll while anything is still ingesting, so Processing becomes Indexed
  // without the user reloading. The real backend may push this instead.
  useEffect(() => {
    if (!documents.some((d) => d.status === 'processing')) return
    const timer = setInterval(load, 2000)
    return () => clearInterval(timer)
  }, [documents, load])

  return (
    <div className="flex flex-col gap-6">
      <UploadForm onUploaded={load} />

      <div>
        <h2 className="text-xl font-semibold">Knowledge base</h2>
        <p className="mt-1 text-sm text-muted">
          {loading
            ? 'Loading documents…'
            : 'Showing ' + documents.length + ' document' + (documents.length === 1 ? '' : 's') + ' you can access.'}
        </p>

        {!loading && (
          <table className="mt-4 w-full max-w-3xl border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className="py-2 pr-4 font-semibold">Name</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Department</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Sensitivity</th>
                <th scope="col" className="py-2 font-semibold">Status</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((d) => (
                <tr key={d.id} className="border-b border-line">
                  <td className="py-2 pr-4">{d.name}</td>
                  <td className="py-2 pr-4 text-muted">{d.department}</td>
                  <td className="py-2 pr-4 capitalize text-muted">{d.sensitivity}</td>
                  <td className="py-2">
                    {d.status === 'processing' ? (
                      <span className="text-warn">Processing…</span>
                    ) : d.status === 'failed' ? (
                      <span className="text-deny">Failed</span>
                    ) : (
                      <span className="text-muted">Indexed</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
