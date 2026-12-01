import { useEffect, useState } from 'react'
import { FileText, MessageSquare, Upload, Users, ScrollText } from 'lucide-react'
import { listDocuments, type DocumentSummary } from '../api/documents'
import { useAuth } from '../auth/useAuth'
import { Button } from '../components/Button'
import type { Screen } from '../components/AppShell'
import {
  STATUS_LABELS,
  describeLoadError,
  formatDate,
  type LoadProblem,
  formatDepartment,
} from './documentDisplay'

/** Shown for figures the backend cannot supply yet. Never rendered as 0 —
 *  unknown and zero are different facts, and this system's whole claim is
 *  that it does not state things it cannot support. */
const UNKNOWN = 'Not yet available'

/** Same rule as the Documents screen: one state at a time, so a failure never
 *  shows counts as if they were real. */
type Load =
  | { kind: 'loading' }
  | { kind: 'ready'; documents: DocumentSummary[] }
  | { kind: 'error'; problem: LoadProblem }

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
  // counts come from the documents the backend returns for this token; the
  // role below only chooses which shortcuts and figures to show
  const { user, getToken, signOut } = useAuth()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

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

  const isAdmin = user?.role === 'super_admin'
  const isEmployee = user?.role === 'employee'

  if (load.kind === 'loading') {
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
            : `Everything here is scoped to ${formatDepartment(user?.department ?? '')}.`}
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

      {load.kind === 'error' ? (
        <div role="alert">
          <p className="text-sm text-deny">{load.problem.message}</p>
          {load.problem.action === 'retry' && (
            <Button variant="secondary" onClick={retry}>Try again</Button>
          )}
          {load.problem.action === 'sign-in' && (
            <Button variant="secondary" onClick={signOut}>Sign in again</Button>
          )}
        </div>
      ) : (
        <DocumentOverview
          documents={load.documents}
          isAdmin={isAdmin}
          department={user?.department}
        />
      )}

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

function DocumentOverview({
  documents,
  isAdmin,
  department,
}: {
  documents: DocumentSummary[]
  isAdmin: boolean
  department?: string
}) {
  const count = (status: DocumentSummary['status']) =>
    documents.filter((d) => d.status === status).length
  // the backend already returns the newest first
  const recent = documents.slice(0, 5)

  return (
    <>
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Documents you can access" value={documents.length} />
        <Stat label={STATUS_LABELS.pending_approval} value={count('pending_approval')} />
        <Stat label={STATUS_LABELS.approved} value={count('approved')} />
        <Stat label={STATUS_LABELS.rejected} value={count('rejected')} />
        {isAdmin ? (
          <Stat label="Copilot queries today" unknown />
        ) : (
          <>
            <Stat label="Department" value={department === undefined ? undefined : formatDepartment(department)} />
            <Stat label="Your recent questions" unknown />
          </>
        )}
      </dl>

      <div>
        <h3 className="font-semibold">Recently added</h3>
        {recent.length === 0 ? (
          <p className="mt-2 text-sm text-muted">No documents to show yet.</p>
        ) : (
          <table className="mt-3 w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className="py-2 pr-4 font-semibold">File</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Department</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Status</th>
                <th scope="col" className="py-2 font-semibold">Added</th>
              </tr>
            </thead>
            <tbody>
              {recent.map((d) => (
                <tr key={d.id} className="border-b border-line">
                  <td className="py-2 pr-4">{d.filename}</td>
                  <td className="py-2 pr-4 text-muted">{formatDepartment(d.owningDepartment)}</td>
                  <td className="py-2 pr-4 text-muted">{STATUS_LABELS[d.status]}</td>
                  <td className="py-2 text-muted">{formatDate(d.uploadedAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}
