import { useCallback, useEffect, useState } from 'react'
import { useUser, useClerk, useAuth as useClerkAuth } from '@clerk/react'
import { AuthContext } from './context'
import type { User } from './context'
import { AccountDisabled, fetchCurrentUser, UserNotProvisioned } from './currentUser'

/**
 * Explicit states rather than a pair of booleans. Resolving the current user
 * can fail in several distinct ways, and neither "not provisioned" nor
 * "disabled" is an error the person can do anything about by retrying.
 */
type Status =
  | { kind: 'loading' }
  | { kind: 'ready'; user: User | null }
  | { kind: 'not-provisioned' }
  | { kind: 'disabled' }
  | { kind: 'error'; message: string }

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const { user: clerkUser, isLoaded } = useUser()
  const { getToken } = useClerkAuth()
  const { signOut } = useClerk()

  const [status, setStatus] = useState<Status>({ kind: 'loading' })

  // name and email from Clerk; role, department and title from PostgreSQL
  const loadUser = useCallback(async (): Promise<User | null> => {
    if (!clerkUser) return null
    return fetchCurrentUser(
      {
        name: clerkUser.fullName,
        email: clerkUser.primaryEmailAddress?.emailAddress ?? null,
      },
      getToken
    )
  }, [clerkUser, getToken])

  // after a profile change: the new values replace the old ones; a failure
  // is the caller's to report, and the user shown stays as it was
  const refreshUser = useCallback(async () => {
    const user = await loadUser()
    setStatus({ kind: 'ready', user })
  }, [loadUser])

  useEffect(() => {
    if (!isLoaded) return
    let cancelled = false

    loadUser()
      .then((user) => {
        if (!cancelled) setStatus({ kind: 'ready', user })
      })
      .catch((cause: unknown) => {
        if (cancelled) return
        if (cause instanceof AccountDisabled) {
          setStatus({ kind: 'disabled' })
          return
        }
        if (cause instanceof UserNotProvisioned) {
          setStatus({ kind: 'not-provisioned' })
          return
        }
        setStatus({
          kind: 'error',
          message:
            cause instanceof Error
              ? cause.message
              : 'Could not load your profile.',
        })
      })

    return () => {
      cancelled = true
    }
  }, [isLoaded, loadUser])

  if (!isLoaded || status.kind === 'loading') {
    return (
      <Centred>
        <p className="text-sm text-muted">Loading…</p>
      </Centred>
    )
  }

  if (status.kind === 'not-provisioned') {
    return (
      <Centred>
        <h1 className="text-lg font-semibold text-ink">
          Your account is not set up yet
        </h1>
        <p className="mt-2 text-sm text-muted">
          You have signed in, but an administrator has not yet given your
          account a role and department. Until they do, there is nothing here
          for you to see.
        </p>
        <button
          type="button"
          onClick={() => signOut()}
          className="mt-4 rounded border border-line px-3 py-1.5 text-sm hover:bg-paper"
        >
          Sign out
        </button>
      </Centred>
    )
  }

  if (status.kind === 'disabled') {
    return (
      <Centred>
        <h1 className="text-lg font-semibold text-ink">Your account has been disabled</h1>
        <p className="mt-2 text-sm text-muted">
          An administrator has disabled your NexaKnow access. If you think this
          is a mistake, contact your administrator.
        </p>
        <button
          type="button"
          onClick={() => signOut()}
          className="mt-4 rounded border border-line px-3 py-1.5 text-sm hover:bg-paper"
        >
          Sign out
        </button>
      </Centred>
    )
  }

  if (status.kind === 'error') {
    return (
      <Centred>
        {/* role="alert" so this is announced rather than silently rendered */}
        <div role="alert">
          <h1 className="text-lg font-semibold text-ink">
            We could not load your profile
          </h1>
          <p className="mt-2 text-sm text-muted">{status.message}</p>
        </div>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="mt-4 rounded border border-line px-3 py-1.5 text-sm hover:bg-paper"
        >
          Try again
        </button>
      </Centred>
    )
  }

  return (
    <AuthContext.Provider
      value={{
        user: status.user,
        signIn: () => {},
        signOut: () => signOut(),
        getToken,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

/** Local only — not exported, so fast refresh stays happy. */
function Centred({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-paper p-4">
      <div className="w-full max-w-sm text-center">{children}</div>
    </div>
  )
}
