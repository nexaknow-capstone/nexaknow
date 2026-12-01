import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { Profile } from './Profile'
import { MANAGER, SUPER_ADMIN, renderSignedIn, respondWith } from './testSupport'

const ADMIN_ME = { id: 'user_2abcDEF', role: 'super_admin', department: 'it', job_title: null }
const MANAGER_ME = { id: 'user_2mgr', role: 'manager', department: 'finance', job_title: 'Finance Lead' }

function calls(fetchMock: ReturnType<typeof respondWith>) {
  return (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(
    ([url, init]) => `${init.method} ${url}`
  )
}

function sentBody(fetchMock: ReturnType<typeof respondWith>, index: number) {
  const [, init] = fetchMock.mock.calls[index] as unknown as [string, RequestInit]
  return JSON.parse(init.body as string)
}

async function typeTitle(value: string) {
  fireEvent.change(await screen.findByLabelText('Job title'), { target: { value } })
}

function save() {
  fireEvent.click(screen.getByRole('button', { name: 'Save job title' }))
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('Profile screen', () => {
  it('shows the title, department and security role separately', async () => {
    respondWith({ status: 200, body: { ...ADMIN_ME, job_title: 'CEO' } })

    renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    expect(screen.getByText('Loading your profile…')).toBeInTheDocument()
    expect(await screen.findByLabelText('Job title')).toHaveValue('CEO')
    expect(screen.getByText('Job title', { selector: 'dt' }).nextSibling).toHaveTextContent('CEO')
    expect(screen.getByText('Department').nextSibling).toHaveTextContent(/^IT$/)
    expect(screen.getByText('Security role').nextSibling).toHaveTextContent('Super Admin')
  })

  // role and department are security settings: there is no way to edit them
  it('offers no way to change the role or department', async () => {
    respondWith({ status: 200, body: ADMIN_ME })

    renderSignedIn(<Profile />, { user: SUPER_ADMIN })
    await screen.findByLabelText('Job title')

    expect(screen.getAllByRole('textbox')).toHaveLength(1)
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  })

  it('saves to the id from /identity/me and refreshes the signed-in user', async () => {
    const fetchMock = respondWith(
      { status: 200, body: ADMIN_ME },
      { status: 200, body: { ...ADMIN_ME, job_title: 'CEO' } }
    )
    const auth = renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    await typeTitle('  CEO ')
    save()

    expect(await screen.findByRole('status')).toHaveTextContent('Job title saved.')
    expect(calls(fetchMock)).toEqual([
      'GET /api/identity/me',
      'PUT /api/identity/users/user_2abcDEF/job-title',
    ])
    expect(sentBody(fetchMock, 1)).toEqual({ job_title: 'CEO' })
    expect(auth.refreshUser).toHaveBeenCalledTimes(1)
    expect(screen.getByText('Job title', { selector: 'dt' }).nextSibling).toHaveTextContent('CEO')
  })

  it('removes the title when the field is left empty', async () => {
    const fetchMock = respondWith(
      { status: 200, body: { ...ADMIN_ME, job_title: 'CEO' } },
      { status: 200, body: ADMIN_ME }
    )
    renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    await typeTitle('   ')
    save()

    await screen.findByRole('status')
    expect(sentBody(fetchMock, 1)).toEqual({ job_title: null })
    expect(screen.getByText('Job title', { selector: 'dt' }).nextSibling).toHaveTextContent('Not set')
  })

  it.each([
    ['too long', 'x'.repeat(101), 'Use at most 100 characters.'],
    // a text input drops line breaks itself; a tab still gets through
    ['a control character', 'C\tEO', 'Remove line breaks and other control characters.'],
  ])('sends nothing for a title that is %s', async (_case, value, message) => {
    const fetchMock = respondWith({ status: 200, body: ADMIN_ME })
    renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    await typeTitle(value)
    save()

    expect(screen.getByText(message)).toBeInTheDocument()
    expect(screen.getByLabelText('Job title')).toHaveAttribute('aria-invalid', 'true')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('accepts exactly 100 characters', async () => {
    const fetchMock = respondWith(
      { status: 200, body: ADMIN_ME },
      { status: 200, body: { ...ADMIN_ME, job_title: 'x'.repeat(100) } }
    )
    renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    await typeTitle('x'.repeat(100))
    save()

    await screen.findByRole('status')
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('shows that it is saving and cannot be sent twice', async () => {
    const fetchMock = vi.fn((_url: string, init: RequestInit) =>
      init.method === 'PUT'
        ? new Promise(() => {})
        : Promise.resolve({
          status: 200,
          ok: true,
          headers: new Headers({ 'Content-Type': 'application/json' }),
          json: async () => ADMIN_ME,
        })
    )
    vi.stubGlobal('fetch', fetchMock)
    renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    await typeTitle('CEO')
    save()

    await vi.waitFor(() => {
      expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
    })
    fireEvent.click(screen.getByRole('button', { name: 'Saving…' }))
    expect(fetchMock.mock.calls.filter(([, init]) => init.method === 'PUT')).toHaveLength(1)
  })

  it.each([
    [422, { detail: 'Job title contains invalid characters' }, 'Remove line breaks and other control characters.'],
    [403, { detail: 'User management not allowed' }, 'Only a Super Admin can change job titles.'],
    [500, { detail: 'psycopg.errors.Whatever' }, 'Your job title could not be saved. Please try again.'],
  ])('explains a %i from the backend safely', async (status, body, message) => {
    respondWith({ status: 200, body: ADMIN_ME }, { status, body })
    const auth = renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    await typeTitle('CEO')
    save()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(message)
    expect(alert).not.toHaveTextContent('psycopg')
    expect(auth.refreshUser).not.toHaveBeenCalled()
  })

  it('asks to sign in again when the session expired while saving', async () => {
    respondWith({ status: 200, body: ADMIN_ME }, { status: 401 })
    const auth = renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    await typeTitle('CEO')
    save()
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in again' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Your session has expired.')
    expect(auth.signOut).toHaveBeenCalled()
  })

  it('says the header may be stale if the user cannot be reloaded', async () => {
    respondWith({ status: 200, body: ADMIN_ME }, { status: 200, body: { ...ADMIN_ME, job_title: 'CEO' } })
    const auth = renderSignedIn(<Profile />, { user: SUPER_ADMIN })
    vi.mocked(auth.refreshUser).mockRejectedValueOnce(new Error('offline'))

    await typeTitle('CEO')
    save()

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Job title saved. Reload the page to see it in the header.'
    )
  })

  it('shows a Manager their title read-only, with no save', async () => {
    const fetchMock = respondWith({ status: 200, body: MANAGER_ME })

    renderSignedIn(<Profile />, { user: MANAGER })

    expect(await screen.findByText('Finance Lead')).toBeInTheDocument()
    expect(screen.getByText(/Only a Super Admin can change job titles/)).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save job title' })).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('offers a retry when the profile cannot be loaded', async () => {
    const fetchMock = respondWith({ status: 500 }, { status: 200, body: ADMIN_ME })
    renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load your profile.')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByLabelText('Job title')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('asks to sign in again when the session expired before loading', async () => {
    respondWith({ status: 401 })

    renderSignedIn(<Profile />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('Your session has expired.')
    expect(screen.getByRole('button', { name: 'Sign in again' })).toBeInTheDocument()
  })
})
