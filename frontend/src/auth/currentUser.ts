import type { Role, User } from './context'

/** What Clerk knows about the signed-in person. Identity only — never RBAC. */
export type ClerkIdentity = {
  name: string | null
  email: string | null
}

/**
 * The Clerk session is valid, but the person has no row in PostgreSQL, so the
 * backend refuses every request (403 "User not provisioned").
 *
 * This is deliberately its own error rather than a fallback to Employee. An
 * unprovisioned person has no access at all, and showing them an Employee
 * dashboard whose every request fails is worse than telling them plainly that
 * their account is not set up.
 */
export class UserNotProvisioned extends Error {
  constructor() {
    super('User not provisioned')
    this.name = 'UserNotProvisioned'
  }
}

/**
 * A Super Admin has disabled this account (offboarding, docs/decisions/0023).
 * The Clerk session may still be valid, but the backend refuses every request
 * (403 "Account disabled"), so the app shows that instead of a broken shell.
 */
export class AccountDisabled extends Error {
  constructor() {
    super('Account disabled')
    this.name = 'AccountDisabled'
  }
}

/** GET /api/identity/me — mirrors CurrentUserResponse on the backend. */
type CurrentUserResponse = {
  id: string
  role: string
  department: string
  job_title?: unknown
}

/** The business title, if the backend sent a usable one. Display only. */
function toJobTitle(value: unknown): string | null {
  return typeof value === 'string' && value.trim() !== '' ? value : null
}

const ROLES: readonly string[] = ['super_admin', 'manager', 'employee']

/**
 * A role the backend sends that we do not recognise resolves to the least
 * privileged one. The frontend is not the security boundary — the backend
 * enforces whatever we render — but showing someone more than they hold is
 * still a bug, so the default leans low rather than high.
 */
function toRole(value: string): Role {
  return ROLES.includes(value) ? (value as Role) : 'employee'
}

/**
 * Resolves the signed-in person's identity and their access.
 *
 * The split matters: name and email come from Clerk, which authenticates;
 * role and department come from PostgreSQL via the backend, which authorises.
 * Clerk's publicMetadata is never consulted — two stores for the same fact
 * drift, and the backend decides from PostgreSQL regardless (agreed with
 * Martin, 12 Oct).
 */
export async function fetchCurrentUser(
  identity: ClerkIdentity,
  getToken: () => Promise<string | null>
): Promise<User> {
  const token = await getToken()

  // Relative path by design: nginx strips /api before forwarding, so the
  // backend receives /identity/me, and the Vite dev proxy does the same
  // locally. No host or port is baked into the bundle.
  const response = await fetch('/api/identity/me', {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    // The endpoint sends Cache-Control: no-store; this keeps the request
    // side honest too, so a stale role is never read from the http cache.
    cache: 'no-store',
  })

  if (response.status === 403) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null
    if (body?.detail === 'Account disabled') throw new AccountDisabled()
    throw new UserNotProvisioned()
  }
  if (!response.ok) {
    throw new Error(`Could not load your profile (${response.status}).`)
  }

  const data = (await response.json()) as CurrentUserResponse

  return {
    name: identity.name ?? identity.email ?? 'Unknown',
    email: identity.email ?? '',
    role: toRole(data.role),
    department: data.department,
    jobTitle: toJobTitle(data.job_title),
  }
}
