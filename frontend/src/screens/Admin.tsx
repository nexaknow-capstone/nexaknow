import { useState } from 'react'
import { RoleBadge } from '../components/RoleBadge'
import { useAuth } from '../auth/useAuth'
import type { Role, User } from '../auth/context'
const INITIAL_USERS: User[] = [
  { name: 'Alex Chen', email: 'admin@nexaknow.demo', role: 'super_admin', department: 'IT', jobTitle: null },
  { name: 'Priya Nair', email: 'manager@nexaknow.demo', role: 'manager', department: 'Finance', jobTitle: null },
  { name: 'Sam Okafor', email: 'employee@nexaknow.demo', role: 'employee', department: 'Operations', jobTitle: null },
]

export function Admin() {
  const { user: currentUser } = useAuth()
  const [users, setUsers] = useState(INITIAL_USERS)
  const [message, setMessage] = useState<string | null>(null)

  function changeRole(email: string, role: Role) {
    setUsers((list) =>
      list.map((u) => (u.email === email ? { ...u, role } : u))
    )
    const changed = users.find((u) => u.email === email)
    setMessage(`${changed?.name} is now ${role}.`)
  }

  return (
    <div>
      <h2 className="text-xl font-semibold">User management</h2>
      <p className="mt-1 text-sm text-muted">
        Preview only: these are sample users, and role changes here are not saved.
      </p>

      <table className="mt-4 w-full max-w-3xl border-collapse text-left text-sm">
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className="py-2 pr-4 font-semibold">Name</th>
            <th scope="col" className="py-2 pr-4 font-semibold">Department</th>
            <th scope="col" className="py-2 pr-4 font-semibold">Role</th>
            <th scope="col" className="py-2 font-semibold">Change role</th>
          </tr>
        </thead>
        <tbody>
          {users.map((u) => {
            const isSelf = u.email === currentUser?.email
            return (
              <tr key={u.email} className="border-b border-line">
                <td className="py-2 pr-4">{u.name}</td>
                <td className="py-2 pr-4 text-muted">{u.department}</td>
                <td className="py-2 pr-4"><RoleBadge role={u.role} /></td>
                <td className="py-2">
                  <label htmlFor={`role-${u.email}`} className="sr-only">
                    Change role for {u.name}
                  </label>
                  <select
                    id={`role-${u.email}`}
                    value={u.role}
                    disabled={isSelf}
                    onChange={(e) => changeRole(u.email, e.target.value as Role)}
                    className="rounded border border-line px-2 py-1 min-h-11 disabled:text-faint"
                  >
                    <option value="employee">Employee</option>
                    <option value="manager">Manager</option>
                    <option value="super_admin">Super Admin</option>
                  </select>
                  {isSelf && (
                    <p className="mt-1 text-xs text-faint">
                      You cannot change your own role.
                    </p>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>

      <div role="status" aria-live="polite" className="mt-4 text-sm text-ok">
        {message}
      </div>
    </div>
  )
}