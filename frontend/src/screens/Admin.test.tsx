import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen, within } from '@testing-library/react'
import { Admin } from './Admin'
import { SUPER_ADMIN, renderSignedIn } from './testSupport'

const ME = { id: 'user_admin', role: 'super_admin', department: 'it', job_title: 'CEO' }
const USERS = [
  { id: 'user_emp', role: 'employee', department: 'finance', job_title: null, active: true, name: 'Prashanna', email: 'p@example.com' },
  { id: 'user_admin', role: 'super_admin', department: 'it', job_title: 'CEO', active: true, name: null, email: null },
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
    // their own department is information, not a field: shown by its label
    expect(screen.queryByLabelText('Department for Name unknown')).not.toBeInTheDocument()
    expect(screen.getByText('IT')).toBeInTheDocument()
    expect(screen.getByText('You cannot change your own role or department.')).toBeInTheDocument()
  })

  // Clerk ids are used in every request but never shown on a user's card
  it('shows no Clerk user id on any card', async () => {
    const fetchMock = backend({
      ...listing,
      'PUT /api/identity/users/user_emp/access': () =>
        json(200, { id: 'user_emp', role: 'manager', department: 'finance', job_title: null, active: true }),
    })
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })
    await screen.findByText('Prashanna')

    expect(document.body.textContent).not.toContain('user_emp')
    expect(document.body.textContent).not.toContain('user_admin')
    fireEvent.change(screen.getByLabelText('Role for Prashanna'), { target: { value: 'manager' } })
    fireEvent.click(screen.getAllByRole('button', { name: 'Save changes' })[0])
    await screen.findByRole('status')
    // the id still identifies the user in the request
    expect((fetchMock.mock.calls as unknown as [string][]).map(([u]) => u)).toContain('/api/identity/users/user_emp/access')
  })

  // the field edits the stored id; the label is only a preview of how it reads
  it('keeps the stored department id in the field, previews its label, and sends the id', async () => {
    const fetchMock = backend({
      ...listing,
      'PUT /api/identity/users/user_emp/access': () =>
        json(200, { id: 'user_emp', role: 'employee', department: 'customer_support', job_title: null, active: true }),
    })
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })

    const field = await screen.findByLabelText('Department for Prashanna')
    expect(field).toHaveValue('finance')
    expect(screen.getByText('Shown as: Finance')).toBeInTheDocument()

    fireEvent.change(field, { target: { value: ' Customer_Support ' } })
    expect(screen.getByText('Shown as: Customer Support')).toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('button', { name: 'Save changes' })[0])

    expect(await screen.findByRole('status')).toHaveTextContent('Saved.')
    const put = (fetchMock.mock.calls as unknown as [string, RequestInit][]).find(([, i]) => i.method === 'PUT')!
    expect(JSON.parse(put[1].body as string)).toEqual({ role: 'employee', department: 'customer_support' })
  })

  it('saves a role change and says so only after the backend confirms', async () => {
    const fetchMock = backend({
      ...listing,
      'PUT /api/identity/users/user_emp/access': () =>
        json(200, { id: 'user_emp', role: 'manager', department: 'finance', job_title: null, active: true }),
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
      'POST /api/identity/users': () => json(201, { id: 'user_2new', role: 'employee', department: 'hr', job_title: null, active: true }),
    })
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })
    await screen.findByText('Prashanna')

    const form = within(screen.getByRole('heading', { name: 'Give a Clerk user access' }).closest('form')!)
    fireEvent.change(form.getByLabelText('Clerk user id'), { target: { value: 'user_2new' } })
    fireEvent.change(form.getByLabelText('New user department'), { target: { value: ' HR ' } })
    expect(form.getByText('Shown as: HR')).toBeInTheDocument()
    fireEvent.click(form.getByRole('button', { name: 'Add user' }))

    // confirmed without repeating the Clerk id
    expect(await form.findByRole('status')).toHaveTextContent(/^Access given\.$/)
    const post = (fetchMock.mock.calls as unknown as [string, RequestInit][]).find(([, i]) => i.method === 'POST')!
    expect(JSON.parse(post[1].body as string)).toEqual({ user_id: 'user_2new', role: 'employee', department: 'hr' })
    await vi.waitFor(() => {
      const lists = (fetchMock.mock.calls as unknown as [string, RequestInit][]).filter(([u]) => u === '/api/identity/users')
      expect(lists.length).toBeGreaterThanOrEqual(3) // initial list, the POST, the reload
    })
  })

  // offboarding (docs/decisions/0023)

  it('disables an account only after confirmation and shows it as disabled', async () => {
    const fetchMock = backend({
      ...listing,
      'PUT /api/identity/users/user_emp/status': () =>
        json(200, { id: 'user_emp', role: 'employee', department: 'finance', job_title: null, active: false }),
    })
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })
    await screen.findByText('Prashanna')

    fireEvent.click(screen.getByRole('button', { name: 'Disable account' }))
    const puts = () => (fetchMock.mock.calls as unknown as [string, RequestInit][]).filter(([, i]) => i.method === 'PUT')
    // nothing is sent until the Super Admin confirms
    expect(puts()).toHaveLength(0)
    fireEvent.click(screen.getByRole('button', { name: 'Confirm disable' }))

    expect(await screen.findByText('Disabled')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Re-enable account' })).toBeInTheDocument()
    expect(JSON.parse(puts()[0][1].body as string)).toEqual({ active: false })
  })

  it('cancelling the confirmation sends nothing', async () => {
    const fetchMock = backend(listing)
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })
    await screen.findByText('Prashanna')

    fireEvent.click(screen.getByRole('button', { name: 'Disable account' }))
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(screen.getByRole('button', { name: 'Disable account' })).toBeInTheDocument()
    expect((fetchMock.mock.calls as unknown as [string, RequestInit][]).some(([, i]) => i.method === 'PUT')).toBe(false)
  })

  it('re-enables a disabled account', async () => {
    const fetchMock = backend({
      ...listing,
      'GET /api/identity/users': () => json(200, [{ ...USERS[0], active: false }, USERS[1]]),
      'PUT /api/identity/users/user_emp/status': () =>
        json(200, { id: 'user_emp', role: 'employee', department: 'finance', job_title: null, active: true }),
    })
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })

    fireEvent.click(await screen.findByRole('button', { name: 'Re-enable account' }))

    expect(await screen.findByRole('button', { name: 'Disable account' })).toBeInTheDocument()
    expect(screen.queryByText('Disabled')).not.toBeInTheDocument()
    const put = (fetchMock.mock.calls as unknown as [string, RequestInit][]).find(([, i]) => i.method === 'PUT')!
    expect(JSON.parse(put[1].body as string)).toEqual({ active: true })
  })

  it('offers no way to disable your own account', async () => {
    backend(listing)
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })
    await screen.findByText('Prashanna')

    // one row is someone else, one is the signed-in Super Admin
    expect(screen.getAllByRole('button', { name: 'Disable account' })).toHaveLength(1)
  })

  it('shows the backend refusal when disabling fails', async () => {
    backend({
      ...listing,
      'PUT /api/identity/users/user_emp/status': () => json(403, { detail: 'User management not allowed' }),
    })
    renderSignedIn(<Admin />, { user: SUPER_ADMIN })
    await screen.findByText('Prashanna')

    fireEvent.click(screen.getByRole('button', { name: 'Disable account' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirm disable' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Only a Super Admin can manage users.')
    expect(screen.queryByText('Disabled')).not.toBeInTheDocument()
  })

  it('rejects a listing without a boolean status', async () => {
    backend({ ...listing, 'GET /api/identity/users': () => json(200, [{ ...USERS[0], active: 'yes' }]) })

    renderSignedIn(<Admin />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load users')
  })
})
