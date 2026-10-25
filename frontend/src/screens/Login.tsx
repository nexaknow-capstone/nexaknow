import { useState } from 'react'
import { Button } from '../components/Button'
import { Input } from '../components/Input'
import { useAuth } from '../auth/useAuth'
import { useScreenTitle } from '../a11y/useScreenTitle'
import type { User } from '../auth/context'

/** Demo accounts until Clerk lands. Chosen to show the RBAC contrast. */
const DEMO_USERS: Record<string, User> = {
  'admin@nexaknow.demo': {
    name: 'Alex Chen',
    email: 'admin@nexaknow.demo',
    role: 'super_admin',
    department: 'IT',
    jobTitle: null,
  },
  'manager@nexaknow.demo': {
    name: 'Priya Nair',
    email: 'manager@nexaknow.demo',
    role: 'manager',
    department: 'Finance',
    jobTitle: null,
  },
  'employee@nexaknow.demo': {
    name: 'Sam Okafor',
    email: 'employee@nexaknow.demo',
    role: 'employee',
    department: 'Operations',
    jobTitle: null,
  },
}

export function Login() {
  const { signIn } = useAuth()
    useScreenTitle('Sign in')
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
        Demo accounts: admin@nexaknow.demo, manager@nexaknow.demo,
        employee@nexaknow.demo. Any password.
      </p>
    </form>
  )
}