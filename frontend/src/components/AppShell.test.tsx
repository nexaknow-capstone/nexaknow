import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi } from 'vitest'
import { screen } from '@testing-library/react'
import { AppShell } from './AppShell'
import { EMPLOYEE, MANAGER, renderSignedIn } from '../screens/testSupport'
import type { User } from '../auth/context'

const CEO: User = {
  name: 'Martin Merino',
  email: 'martin@nexaknow.demo',
  role: 'super_admin',
  department: 'it',
  jobTitle: 'CEO',
}

function renderShell(user: User = CEO) {
  renderSignedIn(
    <AppShell screen="dashboard" onNavigate={vi.fn()}>
      <p>content</p>
    </AppShell>,
    { user }
  )
}

describe('AppShell header', () => {
  it('shows the persisted job title beside the department and the role badge', () => {
    renderShell()

    expect(screen.getByText('Martin Merino')).toBeInTheDocument()
    expect(screen.getByText('CEO · IT')).toBeInTheDocument()
    // the badge still shows the security role, not the title
    expect(screen.getByText('Super Admin')).toBeInTheDocument()
  })

  it('shows only the department when there is no job title', () => {
    renderShell(MANAGER)

    expect(screen.getByText('Finance')).toBeInTheDocument()
    expect(screen.queryByText(/·/)).not.toBeInTheDocument()
  })

  // the title is display data: an Employee titled "CEO" still gets an
  // Employee's navigation and badge
  it('never lets the title change what the role allows', () => {
    renderShell({ ...CEO, role: 'employee' })

    expect(screen.getByText('CEO · IT')).toBeInTheDocument()
    expect(screen.queryByText('Super Admin')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Users|Audit log/ })).not.toBeInTheDocument()
  })

  // the sidebar only hides these; the backend refuses everyone else
  it.each([
    ['a Super Admin', CEO, true],
    ['a Manager', MANAGER, false],
    ['an Employee', EMPLOYEE, false],
  ])('shows Users and Audit log only to a Super Admin (%s)', (_who, user, visible) => {
    renderShell(user)

    for (const name of ['Users', 'Audit log']) {
      const link = screen.queryByRole('button', { name })
      if (visible) expect(link).toBeInTheDocument()
      else expect(link).not.toBeInTheDocument()
    }
  })

  it.each([CEO, MANAGER])('offers every signed-in user their profile', (user) => {
    renderShell(user)

    expect(screen.getByRole('button', { name: 'Profile' })).toBeInTheDocument()
  })
})
