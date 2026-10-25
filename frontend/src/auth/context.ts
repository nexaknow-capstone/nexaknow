import { createContext } from 'react'

export type Role = 'super_admin' | 'manager' | 'employee'

export type User = {
  name: string
  email: string
  role: Role
  department: string
  /** Business title from PostgreSQL, such as "CEO". Display only: never
   *  used for authorization (docs/decisions/0015). */
  jobTitle: string | null
}

export type AuthValue = {
  user: User | null
  signIn: (user: User) => void
  signOut: () => void
  /** Clerk's session token for backend calls (api/http.ts); a fresh one on
   *  every call. The backend decides access from it, never from `user`. */
  getToken: () => Promise<string | null>
  /** Reads the signed-in user again from GET /identity/me, for example after
   *  their job title changed. Rejects if it cannot be read. */
  refreshUser: () => Promise<void>
}

export const AuthContext = createContext<AuthValue | null>(null)