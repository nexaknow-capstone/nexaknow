import { useEffect, useState } from 'react'
import { mockApi } from '../api/mock'
import { useAuth } from '../auth/useAuth'

export function Dashboard() {
  const { user } = useAuth()
  const [count, setCount] = useState<number | null>(null)

  useEffect(() => {
    mockApi
      .listDocuments({
        role: user?.role ?? 'employee',
        department: user?.department ?? '',
      })
      .then((docs) => setCount(docs.length))
      .catch(() => setCount(null))
  }, [user])

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h2 className="text-lg font-semibold">
          Welcome back, {user?.name?.split(' ')[0]}
        </h2>
        <p className="mt-1 text-sm text-muted">
          You are signed in to {user?.department}. What you can see here is
          scoped to your role.
        </p>
      </div>

      <dl className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-md border border-line bg-white p-4">
          <dt className="text-xs font-semibold uppercase tracking-wide text-faint">
            Documents available to you
          </dt>
          <dd className="mt-1 text-2xl font-semibold">
            {count === null ? '—' : count}
          </dd>
        </div>
        <div className="rounded-md border border-line bg-white p-4">
          <dt className="text-xs font-semibold uppercase tracking-wide text-faint">
            Your role
          </dt>
          <dd className="mt-1 text-2xl font-semibold capitalize">
            {user?.role.replace('_', ' ')}
          </dd>
        </div>
        <div className="rounded-md border border-line bg-white p-4">
          <dt className="text-xs font-semibold uppercase tracking-wide text-faint">
            Department
          </dt>
          <dd className="mt-1 text-2xl font-semibold">{user?.department}</dd>
        </div>
      </dl>

      <p className="text-sm text-faint">
        Dashboard content is still being decided — see the build notes.
      </p>
    </div>
  )
}
