import { useEffect, useState } from 'react'
import { ApiError } from '../api/http'
import { getMyProfile } from '../api/profile'
import {
  listUsers,
  provisionUser,
  setUserAccess,
  setUserJobTitle,
  setUserStatus,
  type ManagedUser,
} from '../api/users'
import type { Role } from '../auth/context'
import { ROLE_LABELS } from '../auth/roleLabels'
import { useAuth } from '../auth/useAuth'
import { Button } from '../components/Button'
import { RoleBadge } from '../components/RoleBadge'
import { formatDepartment, normalizeDepartment } from './documentDisplay'

const ROLES: Role[] = ['employee', 'manager', 'super_admin']
const FIELD = 'min-h-11 w-full rounded border border-line bg-white px-2 text-sm text-ink'
const CLERK_USER_ID = /^user_[A-Za-z0-9]+$/

// the backend's fixed messages, translated; anything else gets generic text
const DETAILS: Record<string, string> = {
  'You cannot change your own role or department': 'You cannot change your own role or department.',
  'The last Super Admin cannot be demoted': 'The last Super Admin cannot be demoted.',
  'Department cannot be blank': 'Enter a department.',
  'Department is too long': 'The department name is too long.',
  'Department contains invalid characters': 'Remove line breaks and control characters from the department.',
  'Job title cannot be blank': 'Enter a job title, or leave it empty to remove it.',
  'Job title is too long': 'Use at most 100 characters for the job title.',
  'Job title contains invalid characters': 'Remove line breaks and control characters from the job title.',
  'You cannot disable or enable your own account': 'You cannot disable or enable your own account.',
  'User already provisioned with different details':
    'This person already has an account with a different role or department. Change it in the list instead.',
}

type Problem = { message: string; signIn: boolean }

function describe(error: unknown, fallback: string): Problem {
  if (error instanceof ApiError) {
    if (error.kind === 'no-token' || error.status === 401) {
      return { message: 'Your session has expired. Sign in again.', signIn: true }
    }
    if (error.status === 403) return { message: 'Only a Super Admin can manage users.', signIn: false }
    if (error.status === 404) return { message: 'This user no longer exists. Reload the list.', signIn: false }
    if (error.detail && DETAILS[error.detail]) return { message: DETAILS[error.detail], signIn: false }
    if (error.kind === 'network') return { message: 'Could not reach the server.', signIn: false }
  }
  return { message: fallback, signIn: false }
}

type Load =
  | { kind: 'loading' }
  | { kind: 'ready'; users: ManagedUser[]; selfId: string }
  | { kind: 'error'; problem: Problem }

/**
 * User administration (docs/decisions/0021, 0023): the real list from
 * PostgreSQL, with names from Clerk. Super Admins change other users' role,
 * department and title, disable or re-enable accounts, and give new Clerk
 * users access. The backend authorizes and audits every change; this screen
 * shows success only after it answers.
 */
export function Admin() {
  const { getToken, signOut, refreshUser } = useAuth()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let cancelled = false
    Promise.all([listUsers(getToken), getMyProfile(getToken)])
      .then(([users, me]) => {
        if (!cancelled) setLoad({ kind: 'ready', users, selfId: me.id })
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoad({ kind: 'error', problem: describe(error, 'Could not load users. Please try again.') })
      })
    return () => {
      cancelled = true
    }
  }, [getToken, attempt])

  const reload = () => setAttempt((n) => n + 1)

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h2 className="text-xl font-semibold">User management</h2>
        <p className="mt-1 text-sm text-muted">
          Changes are saved and recorded in the audit log. Roles and departments decide what each
          person can access; job titles are shown to others and grant nothing.
        </p>
      </div>

      {load.kind === 'loading' && <p className="text-sm text-muted">Loading users…</p>}

      {load.kind === 'error' && (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p className="text-sm text-deny">{load.problem.message}</p>
          {load.problem.signIn ? (
            <Button variant="secondary" onClick={signOut}>Sign in again</Button>
          ) : (
            <Button variant="secondary" onClick={() => { setLoad({ kind: 'loading' }); reload() }}>
              Try again
            </Button>
          )}
        </div>
      )}

      {load.kind === 'ready' && (
        <>
          {load.users.length === 0 ? (
            <p className="text-sm text-muted">No users have been given access yet.</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {load.users.map((user) => (
                <UserRow
                  key={user.id}
                  user={user}
                  isSelf={user.id === load.selfId}
                  onSaved={async (saved) => {
                    // the backend's answer replaces the row; name and email stay
                    setLoad((current) =>
                      current.kind === 'ready'
                        ? {
                            ...current,
                            users: current.users.map((u) =>
                              u.id === saved.id ? { ...saved, name: u.name, email: u.email } : u
                            ),
                          }
                        : current
                    )
                    if (user.id === load.selfId) await refreshUser().catch(() => {})
                  }}
                  onSignIn={signOut}
                />
              ))}
            </ul>
          )}
          <ProvisionForm onProvisioned={reload} onSignIn={signOut} />
        </>
      )}
    </div>
  )
}

function UserRow({
  user,
  isSelf,
  onSaved,
  onSignIn,
}: {
  user: ManagedUser
  isSelf: boolean
  onSaved: (saved: ManagedUser) => Promise<void>
  onSignIn: () => void
}) {
  const { getToken } = useAuth()
  const [role, setRole] = useState<Role>(user.role)
  const [department, setDepartment] = useState(user.department)
  const [title, setTitle] = useState(user.jobTitle ?? '')
  const [state, setState] = useState<
    { kind: 'idle' } | { kind: 'saving' } | { kind: 'saved' } | { kind: 'failed'; problem: Problem }
  >({ kind: 'idle' })

  const normalizedDepartment = normalizeDepartment(department)
  const normalizedTitle = title.trim() === '' ? null : title.trim()
  const accessChanged = role !== user.role || normalizedDepartment !== user.department
  const titleChanged = normalizedTitle !== user.jobTitle
  const saving = state.kind === 'saving'
  const label = user.name ?? 'Name unknown'

  async function save() {
    if (saving || (!accessChanged && !titleChanged)) return
    setState({ kind: 'saving' })
    let saved: ManagedUser = user
    try {
      if (accessChanged) saved = await setUserAccess(getToken, user.id, role, normalizedDepartment)
      if (titleChanged) saved = await setUserJobTitle(getToken, user.id, normalizedTitle)
    } catch (error: unknown) {
      // a role change may have been saved before the title failed
      if (saved !== user) await onSaved(saved)
      setState({ kind: 'failed', problem: describe(error, 'The change could not be saved.') })
      return
    }
    setRole(saved.role)
    setDepartment(saved.department)
    setTitle(saved.jobTitle ?? '')
    setState({ kind: 'saved' })
    await onSaved(saved)
  }

  return (
    <li className="rounded-md border border-line bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold text-ink">
            {label}
            {isSelf && <span className="ml-2 text-xs font-normal text-muted">(you)</span>}
          </p>
          <p className="text-xs text-muted">{user.email ?? 'Email unknown'}</p>
        </div>
        <div className="flex items-center gap-2">
          {!user.active && (
            <span className="rounded border border-deny px-2 py-0.5 text-xs font-semibold text-deny">
              Disabled
            </span>
          )}
          <RoleBadge role={user.role} />
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <label className="flex flex-col gap-1 text-xs font-semibold text-ink">
          Role
          <select
            aria-label={`Role for ${label}`}
            value={role}
            disabled={isSelf || saving}
            onChange={(e) => setRole(e.target.value as Role)}
            className={FIELD}
          >
            {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
          </select>
        </label>
        {isSelf ? (
          // your own department cannot change here, so it is shown as text
          <div className="flex flex-col gap-1 text-xs font-semibold text-ink">
            Department
            <p className="min-h-11 py-3 text-sm font-normal">{formatDepartment(user.department)}</p>
          </div>
        ) : (
          <label className="flex flex-col gap-1 text-xs font-semibold text-ink">
            Department
            {/* the stored department id is edited and sent as typed, never its label */}
            <input
              aria-label={`Department for ${label}`}
              value={department}
              disabled={saving}
              maxLength={255}
              onChange={(e) => setDepartment(e.target.value)}
              className={FIELD}
            />
            <DepartmentPreview id={normalizedDepartment} />
          </label>
        )}
        <label className="flex flex-col gap-1 text-xs font-semibold text-ink">
          Job title
          <input
            aria-label={`Job title for ${label}`}
            value={title}
            disabled={saving}
            maxLength={100}
            onChange={(e) => setTitle(e.target.value)}
            className={FIELD}
          />
        </label>
      </div>
      {isSelf && (
        <p className="mt-2 text-xs text-muted">You cannot change your own role or department.</p>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button variant="secondary" onClick={save} disabled={saving || (!accessChanged && !titleChanged)}>
          {saving ? 'Saving…' : 'Save changes'}
        </Button>
        {state.kind === 'saved' && <p role="status" className="text-sm text-ok">Saved.</p>}
        {state.kind === 'failed' && (
          <div role="alert" className="flex flex-wrap items-center gap-2">
            <p className="text-sm text-deny">{state.problem.message}</p>
            {state.problem.signIn && <Button variant="secondary" onClick={onSignIn}>Sign in again</Button>}
          </div>
        )}
      </div>
      {!isSelf && <AccountStatus user={user} label={label} onSaved={onSaved} onSignIn={onSignIn} />}
    </li>
  )
}

/**
 * Offboarding (docs/decisions/0023): disabling takes effect on the person's
 * next request, keeps their record, documents and audit history, and can be
 * undone. Disabling asks for confirmation first; re-enabling does not.
 */
function AccountStatus({
  user,
  label,
  onSaved,
  onSignIn,
}: {
  user: ManagedUser
  label: string
  onSaved: (saved: ManagedUser) => Promise<void>
  onSignIn: () => void
}) {
  const { getToken } = useAuth()
  const [state, setState] = useState<
    { kind: 'idle' } | { kind: 'confirming' } | { kind: 'saving' } | { kind: 'failed'; problem: Problem }
  >({ kind: 'idle' })

  async function apply(active: boolean) {
    setState({ kind: 'saving' })
    try {
      const saved = await setUserStatus(getToken, user.id, active)
      setState({ kind: 'idle' })
      await onSaved(saved)
    } catch (error: unknown) {
      setState({ kind: 'failed', problem: describe(error, 'The account status could not be changed.') })
    }
  }

  const saving = state.kind === 'saving'
  return (
    <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-line pt-3">
      {user.active ? (
        state.kind === 'confirming' ? (
          <>
            <p className="text-sm text-ink">
              Disable {label}? They lose all access on their next request. Their documents and
              audit history are kept.
            </p>
            <Button onClick={() => apply(false)}>Confirm disable</Button>
            <Button variant="secondary" onClick={() => setState({ kind: 'idle' })}>Cancel</Button>
          </>
        ) : (
          <Button variant="secondary" disabled={saving} onClick={() => setState({ kind: 'confirming' })}>
            {saving ? 'Disabling…' : 'Disable account'}
          </Button>
        )
      ) : (
        <>
          <p className="text-sm text-muted">This account is disabled and cannot use NexaKnow.</p>
          <Button variant="secondary" disabled={saving} onClick={() => apply(true)}>
            {saving ? 'Enabling…' : 'Re-enable account'}
          </Button>
        </>
      )}
      {state.kind === 'failed' && (
        <div role="alert" className="flex flex-wrap items-center gap-2">
          <p className="text-sm text-deny">{state.problem.message}</p>
          {state.problem.signIn && <Button variant="secondary" onClick={onSignIn}>Sign in again</Button>}
        </div>
      )}
    </div>
  )
}

// how a typed department id will read everywhere it is shown; the input
// itself keeps the id, which is what is sent
function DepartmentPreview({ id }: { id: string }) {
  if (!id) return null
  return <span className="text-xs font-normal text-muted">Shown as: {formatDepartment(id)}</span>
}

function ProvisionForm({ onProvisioned, onSignIn }: { onProvisioned: () => void; onSignIn: () => void }) {
  const { getToken } = useAuth()
  const [userId, setUserId] = useState('')
  const [role, setRole] = useState<Role>('employee')
  const [department, setDepartment] = useState('')
  const [state, setState] = useState<
    { kind: 'idle' } | { kind: 'saving' } | { kind: 'done'; id: string } | { kind: 'failed'; problem: Problem }
  >({ kind: 'idle' })

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (state.kind === 'saving') return
    // checked exactly, never trimmed: the id must equal the Clerk session's
    if (!CLERK_USER_ID.test(userId)) {
      setState({ kind: 'failed', problem: { message: 'Enter the exact Clerk user id, for example user_2abc…, with no spaces.', signIn: false } })
      return
    }
    const normalizedDepartment = normalizeDepartment(department)
    if (!normalizedDepartment) {
      setState({ kind: 'failed', problem: { message: 'Enter a department.', signIn: false } })
      return
    }
    setState({ kind: 'saving' })
    try {
      const created = await provisionUser(getToken, { userId, role, department: normalizedDepartment })
      setState({ kind: 'done', id: created.id })
      setUserId('')
      setDepartment('')
      onProvisioned()
    } catch (error: unknown) {
      setState({ kind: 'failed', problem: describe(error, 'The user could not be added.') })
    }
  }

  return (
    <form onSubmit={submit} noValidate className="rounded-md border border-line bg-white p-4">
      <h3 className="font-semibold">Give a Clerk user access</h3>
      <p className="mt-1 text-xs text-muted">
        The person must already have a Clerk account. Copy their User ID from the Clerk Dashboard.
      </p>
      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <label className="flex flex-col gap-1 text-xs font-semibold text-ink">
          Clerk user id
          <input value={userId} onChange={(e) => setUserId(e.target.value)} className={FIELD} autoComplete="off" />
        </label>
        <label className="flex flex-col gap-1 text-xs font-semibold text-ink">
          New user role
          <select value={role} onChange={(e) => setRole(e.target.value as Role)} className={FIELD}>
            {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs font-semibold text-ink">
          New user department
          <input value={department} onChange={(e) => setDepartment(e.target.value)} className={FIELD} maxLength={255} />
          <DepartmentPreview id={normalizeDepartment(department)} />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={state.kind === 'saving'}>
          {state.kind === 'saving' ? 'Adding…' : 'Add user'}
        </Button>
        {state.kind === 'done' && <p role="status" className="text-sm text-ok">Access given.</p>}
        {state.kind === 'failed' && (
          <div role="alert" className="flex flex-wrap items-center gap-2">
            <p className="text-sm text-deny">{state.problem.message}</p>
            {state.problem.signIn && <Button variant="secondary" onClick={onSignIn}>Sign in again</Button>}
          </div>
        )}
      </div>
    </form>
  )
}
