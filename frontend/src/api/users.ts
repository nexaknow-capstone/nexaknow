import { ApiError, apiGet, apiPostJson, apiPutJson } from './http'
import type { Role } from '../auth/context'

/**
 * One user as GET /identity/users returns it (docs/decisions/0021). Role,
 * department and title come from PostgreSQL; name and email from Clerk for
 * display only, null when unknown. Nothing here decides access: the backend
 * checks the caller on every request.
 */
export type ManagedUser = {
  id: string
  role: Role
  department: string
  jobTitle: string | null
  /** False while the account is disabled (docs/decisions/0023). */
  active: boolean
  name: string | null
  email: string | null
}

const ROLES: readonly string[] = ['super_admin', 'manager', 'employee']
const USER_ID = /^[A-Za-z0-9_]{1,255}$/

/** Every user. Super Admin only; anyone else gets 403 (audited). */
export async function listUsers(getToken: () => Promise<string | null>): Promise<ManagedUser[]> {
  const body = await apiGet('/identity/users', getToken)
  if (!Array.isArray(body)) throw malformed()
  return body.map((item) => toManagedUser(item, true))
}

/** Changes another user's role and department (Super Admin only). */
export async function setUserAccess(
  getToken: () => Promise<string | null>,
  userId: string,
  role: Role,
  department: string
): Promise<ManagedUser> {
  return toManagedUser(
    await apiPutJson(`/identity/users/${pathId(userId)}/access`, { role, department }, getToken),
    false
  )
}

/** Sets or clears a user's job title (Super Admin only). */
export async function setUserJobTitle(
  getToken: () => Promise<string | null>,
  userId: string,
  jobTitle: string | null
): Promise<ManagedUser> {
  return toManagedUser(
    await apiPutJson(`/identity/users/${pathId(userId)}/job-title`, { job_title: jobTitle }, getToken),
    false
  )
}

/**
 * Disables (offboarding) or re-enables another user (Super Admin only,
 * docs/decisions/0023). The backend refuses a disabled account on every
 * request from then on; nothing here enforces it.
 */
export async function setUserStatus(
  getToken: () => Promise<string | null>,
  userId: string,
  active: boolean
): Promise<ManagedUser> {
  return toManagedUser(
    await apiPutJson(`/identity/users/${pathId(userId)}/status`, { active }, getToken),
    false
  )
}

/** Gives a Clerk user a NexaKnow role and department (POST /identity/users). */
export async function provisionUser(
  getToken: () => Promise<string | null>,
  request: { userId: string; role: Role; department: string }
): Promise<ManagedUser> {
  return toManagedUser(
    await apiPostJson(
      '/identity/users',
      { user_id: request.userId, role: request.role, department: request.department },
      getToken
    ),
    false
  )
}

// only real ids go into a path, so a crafted value can never point elsewhere
function pathId(userId: string): string {
  if (!USER_ID.test(userId)) throw malformed()
  return encodeURIComponent(userId)
}

// checks every field; name and email exist only in the list response
function toManagedUser(item: unknown, withContact: boolean): ManagedUser {
  if (typeof item !== 'object' || item === null || Array.isArray(item)) throw malformed()
  const raw = item as Record<string, unknown>
  const { id, role, department, job_title: jobTitle, active, name, email } = raw
  if (typeof id !== 'string' || id === '') throw malformed()
  if (typeof role !== 'string' || !ROLES.includes(role)) throw malformed()
  if (typeof department !== 'string' || department === '') throw malformed()
  if (jobTitle !== null && typeof jobTitle !== 'string') throw malformed()
  if (typeof active !== 'boolean') throw malformed()
  const optional = (value: unknown) => {
    if (value === undefined && !withContact) return null
    if (value !== null && typeof value !== 'string') throw malformed()
    return value as string | null
  }
  return {
    id,
    role: role as Role,
    department,
    jobTitle: jobTitle as string | null,
    active,
    name: optional(name),
    email: optional(email),
  }
}

function malformed(): ApiError {
  return new ApiError('invalid-response', null, 'Unexpected response from the server.')
}
