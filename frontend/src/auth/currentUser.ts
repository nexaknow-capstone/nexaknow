import type { Role, User } from './context'

/** What Clerk knows about the signed-in person. Identity only. */
export type ClerkIdentity = {
  name: string | null
  email: string | null
  /** Read as a stand-in until the backend endpoint exists. Not authoritative. */
  metadata: { role?: string; department?: string }
}

function toRole(value: string | undefined): Role {
  return value === 'super_admin' || value === 'manager' ? value : 'employee'
}

/**
 * Resolves the signed-in user's role and department.
 *
 * PostgreSQL is the source of truth for RBAC (agreed with Martin, 12 Oct).
 * Clerk authenticates; it does not decide what anyone may see. Until the
 * backend's current-user endpoint exists this reads Clerk publicMetadata as
 * a stand-in, which is explicitly temporary.
 *
 * When the endpoint lands, only this function changes:
 *
 *   const res = await fetch(`${API}/users/me`, {
 *     headers: { Authorization: `Bearer ${await getToken()}` },
 *   })
 *
 * No screen or component touches the role's origin, so nothing else moves.
 */
export async function fetchCurrentUser(
  identity: ClerkIdentity,
  getToken: () => Promise<string | null>
): Promise<User> {
  // Deliberately unused until the backend endpoint exists. Keeping it in the
  // signature means wiring it up changes this function body and nothing else.
  void getToken

  return {
    name: identity.name ?? identity.email ?? 'Unknown',
    email: identity.email ?? '',
    role: toRole(identity.metadata.role),
    department: identity.metadata.department ?? 'Unassigned',
  }
}
