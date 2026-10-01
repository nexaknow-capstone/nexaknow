import { useEffect, useState } from 'react'
import { mockApi } from '../api/mock'
import type { Document } from '../api/types'
import { useAuth } from '../auth/AuthContext'

export function Documents() {
  const { user } = useAuth()
  const [documents, setDocuments] = useState<Document[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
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

  if (loading) return <p className="text-muted text-sm">Loading documents…</p>

  return (
    <div>
      <h2 className="text-xl font-semibold">Knowledge base</h2>
      <p className="mt-1 text-sm text-muted">
        Showing {documents.length} document{documents.length === 1 ? '' : 's'} you
        can access.
      </p>

      <table className="mt-4 w-full max-w-3xl border-collapse text-left text-sm">
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className="py-2 pr-4 font-semibold">Name</th>
            <th scope="col" className="py-2 pr-4 font-semibold">Department</th>
            <th scope="col" className="py-2 font-semibold">Sensitivity</th>
          </tr>
        </thead>
        <tbody>
          {documents.map((d) => (
            <tr key={d.id} className="border-b border-line">
              <td className="py-2 pr-4">{d.name}</td>
              <td className="py-2 pr-4 text-muted">{d.department}</td>
              <td className="py-2 capitalize text-muted">{d.sensitivity}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}