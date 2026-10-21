import { createContext } from 'react'

export type Role = 'super_admin' | 'manager' | 'employee'

export type User = {
  name: string
  email: string
  role: Role
  department: string
}

export type AuthValue = {
  user: User | null
  signIn: (user: User) => void
  signOut: () => void
  /** Clerk's session token for backend calls (api/http.ts); a fresh one on
   *  every call. The backend decides access from it, never from `user`. */
  getToken: () => Promise<string | null>
}

export const AuthContext = createContext<AuthValue | null>(null)