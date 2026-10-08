import type { Role } from '../auth/context'

const LABELS: Record<Role, string> = {
  super_admin: 'Super Admin',
  manager: 'Manager',
  employee: 'Employee',
}

/**
 * Elevated access is marked by a stronger border, not a "higher" colour —
 * these are job functions, not ranks.
 */
export function RoleBadge({ role }: { role: Role }) {
  const elevated = role === 'super_admin'

  return (
    <span
      className={
        'inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ' +
        (elevated ? 'border-brand text-brand' : 'border-line text-muted')
      }
    >
      {LABELS[role]}
      {elevated && <span className="sr-only"> — elevated access</span>}
    </span>
  )
}
