import { useState } from 'react'
import { Button } from './components/Button'
import { Input } from './components/Input'

function App() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  return (
    <div className="min-h-screen bg-paper text-ink p-8">
      <h1 className="font-wordmark text-4xl font-bold text-brand tracking-tight">
  NexaKnow
</h1>
      <p className="text-muted mt-2">Secure Enterprise AI Copilot</p>

      <div className="mt-8 flex flex-col gap-4 max-w-sm">
        <Input
          label="Work email"
          type="email"
          value={email}
          onChange={setEmail}
          autoComplete="username"
        />
        <Input
          label="Password"
          type="password"
          value={password}
          onChange={setPassword}
          autoComplete="current-password"
          error={password.length > 0 && password.length < 8
            ? 'Password must be at least 8 characters'
            : undefined}
        />
        <div className="flex gap-3">
          <Button onClick={() => alert(`Email: ${email}`)}>Sign in</Button>
          <Button variant="secondary">Cancel</Button>
        </div>
      </div>
    </div>
  )
}

export default App