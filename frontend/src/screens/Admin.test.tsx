import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen, within } from '@testing-library/react'
import { Admin } from './Admin'
import { SUPER_ADMIN, renderSignedIn } from './testSupport'

const ME = { id: 'user_admin', role: 'super_admin', department: 'it', job_title: 'CEO' }
const USERS = [
  { id: 'user_emp', role: 'employee', department: 'finance', job_title: null, name: 'Prashanna', email: 'p@example.com' },
  { id: 'user_admin', role: 'super_admin', department: 'it', job_title: 'CEO', name: null, email: null },
]

function json(status: number, body: unknown) {
  return {
    status,
    ok: status >= 200 && status < 300,
    headers: new Headers({ 'Content-Type': 'application/json' }),
    json: async () => body,
  }
}

// answers by method and path, so the order of parallel requests does not matter
function backend(handlers: Record<string, (init: RequestInit) => ReturnType<typeof json>>) {
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    const handler = handlers[`${init.method} ${url}`]
    if (!handler) throw new Error(`unexpected ${init.method} ${url}`)
    return handler(init)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const listing = {
  'GET /api/identity/users': () => json(200, USERS),
  'GET /api/identity/me': () => json(200, ME),
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('Users screen', () => {
  it('shows the real users, with no sample people and no invented names', async () => {
    backend(listing)

    renderSignedIn(<Admin />, { user: SUPER_ADMIN })

    expect(screen.getByText('Loading users…')).toBeInTheDocument()
    expect(await screen.findByText('Prashanna')).toBeInTheDocument()
    expect(screen.getByText('p@example.com')).toBeInTheDocument()
    expect(screen.getByText('Name unknown')).toBeInTheDocument()
    expect(screen.queryByText(/Alex Chen|Priya Nair|Sam Okafor|Preview only/)).not.toBeInTheDocument()
  })

  it('does not let a Super Admin change their own role or department', async () => {
    backend(listing)

    renderSignedIn(<Admin />, { user: SUPER_ADMIN })

    expect(await screen.findByLabelText('Role for Name unknown')).toBeDisabled()
    expect(screen.getByLabelText('Department for Name unknown')).toBeDisabled()
    expect(screen.getByText('You cannot change your own role or department.')).toBeInTheDocument()
  })

  it('saves a role change and says so only after the backend confirms', async () => {
    const fetchMock = backend({
      ...listing,
      'PUT /api/identity/users/user_emp/access': () =>
        json(200, { id: 'user_emp', role: 'manager', department: 'finance', job_title: null }),
    })
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })

    fireEvent.change(await screen.findByLabelText('Role for Prashanna'), { target: { value: 'manager' } })
    fireEvent.click(screen.getAllByRole('button', { name: 'Save changes' })[0])

    expect(await screen.findByRole('status')).toHaveTextContent('Saved.')
    const put = (fetchMock.mock.calls as unknown as [string, RequestInit][]).find(([, i]) => i.method === 'PUT')!
    expect(JSON.parse(put[1].body as string)).toEqual({ role: 'manager', department: 'finance' })
  })

  it('shows the backend refusal and no success when a change is refused', async () => {
    backend({
      ...listing,
      'PUT /api/identity/users/user_emp/access': () => json(409, { detail: 'The last Super Admin cannot be demoted' }),
    })
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })

    fireEvent.change(await screen.findByLabelText('Role for Prashanna'), { target: { value: 'manager' } })
    fireEvent.click(screen.getAllByRole('button', { name: 'Save changes' })[0])

    expect(await screen.findByRole('alert')).toHaveTextContent('The last Super Admin cannot be demoted.')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('says access is denied when the backend refuses the list', async () => {
    backend({ ...listing, 'GET /api/identity/users': () => json(403, { detail: 'User management not allowed' }) })

    renderSignedIn(<Admin />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('Only a Super Admin can manage users.')
  })

  it('refuses a Clerk id with spaces before sending anything', async () => {
    const fetchMock = backend(listing)
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })
    await screen.findByText('Prashanna')

    const form = within(screen.getByRole('heading', { name: 'Give a Clerk user access' }).closest('form')!)
    fireEvent.change(form.getByLabelText('Clerk user id'), { target: { value: ' user_2new' } })
    fireEvent.change(form.getByLabelText('New user department'), { target: { value: 'hr' } })
    fireEvent.click(form.getByRole('button', { name: 'Add user' }))

    expect(form.getByRole('alert')).toHaveTextContent('Enter the exact Clerk user id')
    expect((fetchMock.mock.calls as unknown as [string, RequestInit][]).some(([, i]) => i.method === 'POST')).toBe(false)
  })

  it('adds a user through provisioning and reloads the list', async () => {
    const fetchMock = backend({
      ...listing,
      'POST /api/identity/users': () => json(201, { id: 'user_2new', role: 'employee', department: 'hr', job_title: null }),
    })
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })
    await screen.findByText('Prashanna')

    const form = within(screen.getByRole('heading', { name: 'Give a Clerk user access' }).closest('form')!)
    fireEvent.change(form.getByLabelText('Clerk user id'), { target: { value: 'user_2new' } })
    fireEvent.change(form.getByLabelText('New user department'), { target: { value: ' HR ' } })
    fireEvent.click(form.getByRole('button', { name: 'Add user' }))

    expect(await form.findByRole('status')).toHaveTextContent('Access given to user_2new.')
    const post = (fetchMock.mock.calls as unknown as [string, RequestInit][]).find(([, i]) => i.method === 'POST')!
    expect(JSON.parse(post[1].body as string)).toEqual({ user_id: 'user_2new', role: 'employee', department: 'hr' })
    await vi.waitFor(() => {
      const lists = (fetchMock.mock.calls as unknown as [string, RequestInit][]).filter(([u]) => u === '/api/identity/users')
      expect(lists.length).toBeGreaterThanOrEqual(3) // initial list, the POST, the reload
    })
  })
})
