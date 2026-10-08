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
}

export const AuthContext = createContext<AuthValue | null>(null)