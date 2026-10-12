import { useEffect, useState } from 'react'
import { useUser, useClerk, useAuth as useClerkAuth } from '@clerk/react'
import { AuthContext } from './context'
import type { User } from './context'
import { fetchCurrentUser } from './currentUser'

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const { user: clerkUser, isLoaded } = useUser()
  const { getToken } = useClerkAuth()
  const { signOut } = useClerk()

  const [user, setUser] = useState<User | null>(null)
  const [resolving, setResolving] = useState(true)

  useEffect(() => {
    if (!isLoaded) return
    let cancelled = false

    async function resolve() {
      if (!clerkUser) return null
      return fetchCurrentUser(
        {
          name: clerkUser.fullName,
          email: clerkUser.primaryEmailAddress?.emailAddress ?? null,
          metadata: clerkUser.publicMetadata as {
            role?: string
            department?: string
          },
        },
        getToken
      )
    }

    resolve().then((resolved) => {
      if (cancelled) return
      setUser(resolved)
      setResolving(false)
    })

    return () => {
      cancelled = true
    }
  }, [isLoaded, clerkUser, getToken])

  if (!isLoaded || resolving) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper">
        <p className="text-sm text-muted">Loading…</p>
      </div>
    )
  }

  return (
    <AuthContext.Provider
      value={{ user, signIn: () => {}, signOut: () => signOut() }}
    >
      {children}
    </AuthContext.Provider>
  )
}
