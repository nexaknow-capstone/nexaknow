import { useUser, useClerk } from '@clerk/react'
import { AuthContext, type Role, type User } from './context'

/** Role and department live in Clerk publicMetadata; the backend reads the
 *  same values from its own users table and is the actual authority. */
function toUser(clerkUser: ReturnType<typeof useUser>['user']): User | null {
  if (!clerkUser) return null

  const meta = clerkUser.publicMetadata as {
    role?: string
    department?: string
  }

  const role: Role =
    meta.role === 'super_admin' || meta.role === 'manager'
      ? meta.role
      : 'employee'

  return {
    name: clerkUser.fullName ?? clerkUser.primaryEmailAddress?.emailAddress ?? 'Unknown',
    email: clerkUser.primaryEmailAddress?.emailAddress ?? '',
    role,
    department: meta.department ?? 'Unassigned',
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const { user: clerkUser, isLoaded } = useUser()
  const { signOut } = useClerk()

  if (!isLoaded) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper">
        <p className="text-sm text-muted">Loading…</p>
      </div>
    )
  }

  return (
    <AuthContext.Provider
      value={{
        user: toUser(clerkUser),
        signIn: () => {},
        signOut: () => signOut(),
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
