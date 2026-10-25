import { useEffect, useState } from 'react'
import { listDeletionRequests, type DeletionRequestItem } from '../api/deletion'
import { useAuth } from '../auth/useAuth'
import { describeDeletionError, formatDateTime } from '../screens/documentDisplay'

const STATUS_LABELS: Record<DeletionRequestItem['status'], string> = {
  pending: 'Pending',
  cancelled: 'Cancelled',
  rejected: 'Rejected',
  approved: 'Approved',
}

/** A Manager's own deletion requests: status and dates only, never purge
 *  details (docs/decisions/0020, approved 37). */
export function MyDeletionRequests({ refresh }: { refresh: number }) {
  const { getToken } = useAuth()
  const [requests, setRequests] = useState<DeletionRequestItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    listDeletionRequests(getToken)
      .then((items) => { if (!cancelled) { setRequests(items); setError(null) } })
      .catch((e: unknown) => { if (!cancelled) setError(describeDeletionError(e, 'Could not load your requests.').message) })
    return () => { cancelled = true }
  }, [getToken, refresh])

  if (error) return <p role="alert" className="text-sm text-deny">{error}</p>
  if (!requests || requests.length === 0) return null
  return (
    <section aria-labelledby="my-requests" className="rounded-md border border-line bg-white p-5">
      <h2 id="my-requests" className="text-lg font-semibold">My deletion requests</h2>
      <ul className="mt-2 flex flex-col gap-1 text-sm">
        {requests.map((r) => (
          <li key={r.id}>
            {r.filename ?? 'Document no longer available'} · {STATUS_LABELS[r.status]} · requested{' '}
            {formatDateTime(r.requestedAt)}
            {r.decidedAt && ` · decided ${formatDateTime(r.decidedAt)}`}
          </li>
        ))}
      </ul>
    </section>
  )
}
