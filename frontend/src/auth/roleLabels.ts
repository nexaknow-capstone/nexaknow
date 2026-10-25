import type { Role } from './context'

/** How each security role is named on screen. */
export const ROLE_LABELS: Record<Role, string> = {
  super_admin: 'Super Admin',
  manager: 'Manager',
  employee: 'Employee',
}
