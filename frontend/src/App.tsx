import { useState } from 'react'
import { SignIn, Show } from '@clerk/react'
import { AppShell, type Screen } from './components/AppShell'
import { Dashboard } from './screens/Dashboard'
import { Chat } from './screens/Chat'
import { Documents } from './screens/Documents'
import { Admin } from './screens/Admin'
import { Audit } from './screens/Audit'
import { Profile } from './screens/Profile'

function App() {
  const [screen, setScreen] = useState<Screen>('dashboard')

  return (
    <>
      <Show when="signed-out">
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
            <SignIn routing="hash" />
          </div>
        </div>
      </Show>

      <Show when="signed-in">
        <AppShell screen={screen} onNavigate={setScreen}>
          {screen === 'dashboard' && <Dashboard onNavigate={setScreen} />}
          {screen === 'chat' && <Chat />}
          {screen === 'documents' && <Documents />}
          {screen === 'users' && <Admin />}
          {screen === 'audit' && <Audit />}
          {screen === 'profile' && <Profile />}
        </AppShell>
      </Show>
    </>
  )
}

export default App
