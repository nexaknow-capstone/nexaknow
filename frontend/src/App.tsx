import { useState } from 'react'
import { useAuth } from './auth/AuthContext'
import { Login } from './screens/Login'
import { Chat } from './screens/Chat'
import { Documents } from './screens/Documents'
import { Admin } from './screens/Admin'
import { Button } from './components/Button'
import { RoleBadge } from './components/RoleBadge'

type Screen = 'chat' | 'documents' | 'admin'

function App() {
  const { user, signOut } = useAuth()
  const [screen, setScreen] = useState<Screen>('chat')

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

      {user && (
        <nav aria-label="Main" className="mb-6 flex gap-2">
          <Button
            variant={screen === 'chat' ? 'primary' : 'secondary'}
            onClick={() => setScreen('chat')}
          >
            Chat
          </Button>

          <Button
            variant={screen === 'documents' ? 'primary' : 'secondary'}
            onClick={() => setScreen('documents')}
          >
            Documents
          </Button>

          {user.role === 'admin' && (
            <Button
              variant={screen === 'admin' ? 'primary' : 'secondary'}
              onClick={() => setScreen('admin')}
            >
              Admin
            </Button>
          )}
        </nav>
      )}

      {!user ? (
        <Login />
      ) : screen === 'chat' ? (
        <Chat />
      ) : screen === 'documents' ? (
        <Documents />
      ) : (
        <Admin />
      )}
    </div>
  )
}

export default App