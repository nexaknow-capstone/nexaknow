import { useEffect, useState } from 'react'
import { FileText, MessageSquare, Upload, Users, ScrollText } from 'lucide-react'
import { mockApi } from '../api/mock'
import type { Document } from '../api/types'
import { useAuth } from '../auth/useAuth'
import type { Screen } from '../components/AppShell'

/** Shown for figures the backend cannot supply yet. Never rendered as 0 —
 *  unknown and zero are different facts, and this system's whole claim is
 *  that it does not state things it cannot support. */
const UNKNOWN = 'Not yet available'

function formatDate(iso?: string) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('en-AU', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

function Stat({
  label,
  value,
  unknown,
}: {
  label: string
  value?: number | string
  unknown?: boolean
}) {
  return (
    <div className="rounded-md border border-line bg-white p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-faint">
        {label}
      </p>
      {unknown ? (
        <p className="mt-1 text-sm text-muted">{UNKNOWN}</p>
      ) : (
        <p className="mt-1 text-2xl font-semibold">{value}</p>
      )}
    </div>
  )
}

function Action({
  label,
  Icon,
  onClick,
}: {
  label: string
  Icon: typeof FileText
  onClick: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex items-center gap-3 rounded-md border border-line bg-white px-4 py-3 text-left text-sm font-semibold hover:bg-paper"
    >
      <Icon size={16} aria-hidden="true" className="shrink-0 text-brand" />
      {label}
    </button>
  )
}

export function Dashboard({ onNavigate }: { onNavigate: (s: Screen) => void }) {
  const { user } = useAuth()
  const [documents, setDocuments] = useState<Document[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    mockApi
      .listDocuments({
        role: user?.role ?? 'employee',
        department: user?.department ?? '',
      })
      .then((docs) => {
        if (cancelled) return
        setDocuments(docs)
        setLoading(false)
      })
      .catch(() => {
        if (cancelled) return
        setDocuments([])
        setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [user])

  const isAdmin = user?.role === 'super_admin'
  const isEmployee = user?.role === 'employee'

  const pending = documents.filter((d) => d.status === 'processing').length
  const confidential = documents.filter(
    (d) => d.sensitivity === 'confidential'
  ).length

  const recent = [...documents]
    .filter((d) => d.uploadedAt)
    .sort((a, b) => (b.uploadedAt ?? '').localeCompare(a.uploadedAt ?? ''))
    .slice(0, 5)

  if (loading) {
    return <p className="text-sm text-muted">Loading dashboard…</p>
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h2 className="text-lg font-semibold">
          Welcome back, {user?.name?.split(' ')[0] ?? 'there'}
        </h2>
        <p className="mt-1 text-sm text-muted">
          {isAdmin
            ? 'You can see every department. Actions are recorded in the audit log.'
            : `Everything here is scoped to ${user?.department}.`}
        </p>
      </div>

      {isEmployee && (
        <button
          type="button"
          onClick={() => onNavigate('chat')}
          className="flex items-center gap-4 rounded-md border border-brand bg-brand-soft p-5 text-left hover:opacity-90"
        >
          <MessageSquare size={24} aria-hidden="true" className="shrink-0 text-brand" />
          <span>
            <span className="block font-semibold text-brand">
              Ask the Copilot
            </span>
            <span className="block text-sm text-muted">
              Answers come from documents you have access to, with sources.
            </span>
          </span>
        </button>
      )}

      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Documents you can access" value={documents.length} />
        <Stat label="Pending processing" value={pending} />
        {isAdmin ? (
          <>
            <Stat label="Confidential" value={confidential} />
            <Stat label="Copilot queries today" unknown />
          </>
        ) : (
          <>
            <Stat label="Department" value={user?.department} />
            <Stat label="Your recent questions" unknown />
          </>
        )}
      </dl>

      <div>
        <h3 className="font-semibold">Recently added</h3>
        {recent.length === 0 ? (
          <p className="mt-2 text-sm text-muted">
            Nothing uploaded yet. Add a document to get started.
          </p>
        ) : (
          <table className="mt-3 w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className="py-2 pr-4 font-semibold">Name</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Department</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Added by</th>
                <th scope="col" className="py-2 font-semibold">Added</th>
              </tr>
            </thead>
            <tbody>
              {recent.map((d) => (
                <tr key={d.id} className="border-b border-line">
                  <td className="py-2 pr-4">{d.name}</td>
                  <td className="py-2 pr-4 text-muted">{d.department}</td>
                  <td className="py-2 pr-4 text-muted">{d.uploadedBy ?? '—'}</td>
                  <td className="py-2 text-muted">{formatDate(d.uploadedAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div>
        <h3 className="font-semibold">Quick actions</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {!isEmployee && (
            <Action
              label="Ask the Copilot"
              Icon={MessageSquare}
              onClick={() => onNavigate('chat')}
            />
          )}
          <Action
            label="Browse documents"
            Icon={FileText}
            onClick={() => onNavigate('documents')}
          />
          {!isEmployee && (
            <Action
              label="Upload a document"
              Icon={Upload}
              onClick={() => onNavigate('documents')}
            />
          )}
          {isAdmin && (
            <Action
              label="Manage users"
              Icon={Users}
              onClick={() => onNavigate('users')}
            />
          )}
          {isAdmin && (
            <Action
              label="View audit log"
              Icon={ScrollText}
              onClick={() => onNavigate('audit')}
            />
          )}
        </div>
      </div>
    </div>
  )
}
