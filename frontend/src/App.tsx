import { useState } from 'react'
import { useAuth } from './auth/useAuth'
import { AppShell, type Screen } from './components/AppShell'
import { Login } from './screens/Login'
import { Dashboard } from './screens/Dashboard'
import { Chat } from './screens/Chat'
import { Documents } from './screens/Documents'
import { Admin } from './screens/Admin'

function App() {
  const { user } = useAuth()
  const [screen, setScreen] = useState<Screen>('dashboard')

  if (!user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper p-4 text-ink">
        <div className="w-full max-w-sm">
          <div className="mb-6 text-center">
            <h1 className="font-wordmark text-3xl font-bold tracking-tight text-brand">
              NexaKnow
            </h1>
            <p className="mt-1 text-sm text-muted">
              Secure Enterprise AI Copilot
            </p>
          </div>
          <div className="rounded-md border border-line bg-white p-6">
            <Login />
          </div>
        </div>
      </div>
    )
  }

  return (
    <AppShell screen={screen} onNavigate={setScreen}>
      {screen === 'dashboard' && <Dashboard onNavigate={setScreen} />}
      {screen === 'chat' && <Chat />}
      {screen === 'documents' && <Documents />}
      {screen === 'users' && <Admin />}
      {screen === 'audit' && (
        <p className="text-sm text-muted">Audit log — not built yet.</p>
      )}
    </AppShell>
  )
}

export default App
