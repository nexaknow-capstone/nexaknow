import { useState } from 'react'
import { Button } from '../components/Button'
import { Input } from '../components/Input'
import { useAuth, type User } from '../auth/AuthContext'

/** Demo accounts until Clerk lands. Chosen to show the RBAC contrast. */
const DEMO_USERS: Record<string, User> = {
  'sarah.k@company.com': {
    name: 'Sarah Kim',
    email: 'sarah.k@company.com',
    role: 'manager',
    department: 'Finance',
  },
  'tom.b@company.com': {
    name: 'Tom Baker',
    email: 'tom.b@company.com',
    role: 'employee',
    department: 'Operations',
  },
}

export function Login() {
  const { signIn } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | undefined>()

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const user = DEMO_USERS[email.toLowerCase().trim()]
    if (!user) {
      setError('No account matches that email address.')
      return
    }
    setError(undefined)
    signIn(user)
  }

  return (
    <form onSubmit={submit} className="flex max-w-sm flex-col gap-4">
      <Input
        label="Work email"
        type="email"
        value={email}
        onChange={setEmail}
        autoComplete="username"
        error={error}
      />
      <Input
        label="Password"
        type="password"
        value={password}
        onChange={setPassword}
        autoComplete="current-password"
      />
      <Button type="submit">Sign in</Button>

      <p className="text-sm text-faint">
        Demo accounts: sarah.k@company.com (Finance manager) or
        tom.b@company.com (Operations employee). Any password.
      </p>
    </form>
  )
}