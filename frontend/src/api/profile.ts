import { ApiError, apiGet, apiPutJson } from './http'
import type { Role } from '../auth/context'

/**
 * The signed-in user as GET /identity/me returns it. `id` is the Clerk user
 * id the backend verified from the session token; it is the only id this
 * module ever sends back (docs/decisions/0018).
 */
export type Profile = {
  id: string
  role: Role
  department: string
  jobTitle: string | null
}

const ROLES: readonly string[] = ['super_admin', 'manager', 'employee']
// Clerk user ids such as user_2abc…; anything else is not put into a path
const USER_ID = /^[A-Za-z0-9_]{1,255}$/

export async function getMyProfile(getToken: () => Promise<string | null>): Promise<Profile> {
  return toProfile(await apiGet('/identity/me', getToken))
}

/**
 * Sets the signed-in user's own job title (PUT /identity/users/{id}/job-title,
 * docs/decisions/0015). `profile` must come from getMyProfile, never from
 * typed text. Only a Super Admin may change titles: the backend refuses
 * anyone else with 403 and audits it. `null` clears the title.
 */
export async function setMyJobTitle(
  getToken: () => Promise<string | null>,
  profile: Profile,
  jobTitle: string | null
): Promise<Profile> {
  if (!USER_ID.test(profile.id)) throw malformed()
  const saved = toProfile(
    await apiPutJson(
      `/identity/users/${encodeURIComponent(profile.id)}/job-title`,
      { job_title: jobTitle },
      getToken
    )
  )
  // the answer must be about the same person
  if (saved.id !== profile.id) throw malformed()
  return saved
}

// both endpoints answer { id, role, department, job_title }; every field is
// checked and only these four are kept
function toProfile(body: unknown): Profile {
  if (typeof body !== 'object' || body === null || Array.isArray(body)) throw malformed()
  const raw = body as Record<string, unknown>
  const { id, role, department, job_title: jobTitle } = raw
  if (typeof id !== 'string' || !USER_ID.test(id)) throw malformed()
  if (typeof role !== 'string' || !ROLES.includes(role)) throw malformed()
  if (typeof department !== 'string' || department === '') throw malformed()
  if (jobTitle !== null && typeof jobTitle !== 'string') throw malformed()
  return { id, role: role as Role, department, jobTitle }
}

function malformed(): ApiError {
  return new ApiError('invalid-response', null, 'Unexpected response from the server.')
}
