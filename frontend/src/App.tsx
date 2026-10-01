import { useAuth } from './auth/AuthContext'
import { Login } from './screens/Login'
import { Chat } from './screens/Chat'
import { Button } from './components/Button'
import { RoleBadge } from './components/RoleBadge'

function App() {
  const { user, signOut } = useAuth()

  return (
    <div className="min-h-screen bg-paper text-ink p-8">
      <header className="mb-8 flex items-start justify-between">
        <div>
          <h1 className="font-wordmark text-4xl font-bold text-brand tracking-tight">
            NexaKnow
          </h1>
          <p className="text-muted mt-1">Secure Enterprise AI Copilot</p>
        </div>

                {user && (
          <div className="flex items-center gap-4">
                        <div className="rounded-md border border-line bg-white px-4 py-2">
              <p className="font-semibold">{user.name}</p>
              <div className="mt-1 flex items-center gap-2">
                <RoleBadge role={user.role} />
                <span className="text-sm text-muted">{user.department}</span>
              </div>
            </div>
            <Button variant="secondary" onClick={signOut}>
              Sign out
            </Button>
          </div>
        )}
      </header>

      {user ? <Chat /> : <Login />}
    </div>
  )
}

export default App