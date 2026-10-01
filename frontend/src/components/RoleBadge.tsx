import type { Role } from '../auth/AuthContext'

/**
 * Admin is marked by a stronger border, not a "higher" colour —
 * these are job functions, not ranks. Elevated permission is worth
 * signalling; prestige is not.
 */
export function RoleBadge({ role }: { role: Role }) {
  const elevated = role === 'admin'

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${
        elevated ? 'border-brand text-brand' : 'border-line text-muted'
      }`}
    >
      {role}
      {elevated && <span className="sr-only"> — elevated access</span>}
    </span>
  )
}