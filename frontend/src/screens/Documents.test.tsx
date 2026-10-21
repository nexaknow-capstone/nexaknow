import '@testing-library/jest-dom/vitest'
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { Documents } from './Documents'
import { AuthContext, type AuthValue } from '../auth/context'
import { MANAGER, backendDocument, renderSignedIn, respondWith } from './testSupport'

const approved = backendDocument({
  id: '0b6d5c1e-8f2a-4c3b-9d4e-5f6a7b8c9d0e',
  filename: 'Handbook.docx',
  status: 'approved',
  size_bytes: 3 * 1024 * 1024,
  reviewed_by: 'user_admin_clerk_id',
  reviewed_at: '2026-10-16T10:30:00Z',
})
const pending = backendDocument()
const rejected = backendDocument({
  id: '9a1b2c3d-4e5f-4a6b-8c7d-0e1f2a3b4c5d',
  filename: 'Old Policy.txt',
  status: 'rejected',
})

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('Documents screen', () => {
  it('shows a loading state, then the documents from the real API', async () => {
    respondWith({ status: 200, body: [approved, pending, rejected] })

    renderSignedIn(<Documents />)

    expect(screen.getByText('Loading documents…')).toBeInTheDocument()
    const rows = await screen.findAllByRole('row')
    expect(rows).toHaveLength(4) // header + 3 documents
    const handbook = within(rows[1])
    expect(handbook.getByText('Handbook.docx')).toBeInTheDocument()
    expect(handbook.getByText('finance')).toBeInTheDocument()
    expect(handbook.getByText('Approved')).toBeInTheDocument()
    expect(handbook.getByText('3.0 MB')).toBeInTheDocument()
    expect(handbook.getByText('15 Oct 2026')).toBeInTheDocument()
    expect(within(rows[2]).getByText('Pending approval')).toBeInTheDocument()
    expect(within(rows[3]).getByText('Rejected')).toBeInTheDocument()
  })

  it('asks the backend with the Clerk token and sends no role or department', async () => {
    const fetchMock = respondWith({ status: 200, body: [] })

    const auth = renderSignedIn(<Documents />)
    await screen.findByText('No documents are available to you yet.')

    expect(auth.getToken).toHaveBeenCalled()
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/documents')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer session-token')
    expect(init.body).toBeUndefined()
  })

  it('shows an empty state when the user may see no documents', async () => {
    respondWith({ status: 200, body: [] })

    renderSignedIn(<Documents />)

    expect(await screen.findByText('No documents are available to you yet.')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('shows an error, no documents and no former mock data when the API fails', async () => {
    respondWith({ status: 500, body: { detail: 'Internal Server Error' } })

    renderSignedIn(<Documents />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load documents.')
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.queryByText(/Employee Handbook|Q3 Budget Report/)).not.toBeInTheDocument()
  })

  it('retries after an error and shows the fresh result', async () => {
    const fetchMock = respondWith({ status: 500 }, { status: 200, body: [pending] })

    renderSignedIn(<Documents />)
    fireEvent.click(await screen.findByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('Q3 Budget.pdf')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('asks the person to sign in again on 401, without a retry', async () => {
    respondWith({ status: 401 })

    const auth = renderSignedIn(<Documents />)
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in again' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Your session has expired.')
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
    expect(auth.signOut).toHaveBeenCalled()
  })

  it('sends nothing and asks to sign in when Clerk has no token', async () => {
    const fetchMock = respondWith({ status: 200, body: [pending] })

    renderSignedIn(<Documents />, { token: null })

    expect(await screen.findByRole('alert')).toHaveTextContent('Your session has expired.')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('says access is denied on 403 and offers no retry', async () => {
    respondWith({ status: 403, body: { detail: 'Access denied' } })

    renderSignedIn(<Documents />)

    expect(await screen.findByRole('alert')).toHaveTextContent('You do not have access to documents.')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('offers no sensitivity, upload, delete, recycle bin, restore or purge', async () => {
    respondWith({ status: 200, body: [approved, pending] })

    renderSignedIn(<Documents />)
    await screen.findByText('Handbook.docx')

    expect(
      screen.queryByText(/sensitivity|confidential|internal|recycle bin|restore|purge|delete|upload a|add a document/i)
    ).not.toBeInTheDocument()
    const buttons = screen.getAllByRole('button').map((b) => b.textContent)
    expect(buttons).toEqual(['Handbook.docx — view details', 'Q3 Budget.pdf — view details'])
  })

  it('shows real details and never presents a Clerk id as a name', async () => {
    respondWith({ status: 200, body: [approved] })

    renderSignedIn(<Documents />)
    fireEvent.click(await screen.findByRole('button', { name: /Handbook.docx/ }))

    const dialog = within(screen.getByRole('dialog'))
    expect(dialog.getByText('application/pdf')).toBeInTheDocument()
    expect(dialog.getByText('16 Oct 2026')).toBeInTheDocument()
    expect(screen.queryByText(/user_.*clerk_id/)).not.toBeInTheDocument()
    expect(screen.queryByText(/uploaded by|cited/i)).not.toBeInTheDocument()
  })

  // when the token source changes while a request is open (a new Clerk
  // instance), the effect starts again; the earlier, discarded request must
  // not replace the current result if it answers late
  it('ignores a late answer from a discarded request', async () => {
    const answers: Array<(body: unknown) => void> = []
    vi.stubGlobal('fetch', vi.fn(() => new Promise((resolve) => {
      answers.push((body) => resolve({
        status: 200,
        ok: true,
        headers: new Headers({ 'Content-Type': 'application/json' }),
        json: async () => body,
      }))
    })))
    const auth = (token: string): AuthValue => ({
      user: MANAGER, signIn: vi.fn(), signOut: vi.fn(), getToken: async () => token,
    })

    const { rerender } = render(
      <AuthContext.Provider value={auth('first')}><Documents /></AuthContext.Provider>
    )
    await vi.waitFor(() => expect(answers).toHaveLength(1))
    rerender(<AuthContext.Provider value={auth('second')}><Documents /></AuthContext.Provider>)
    await vi.waitFor(() => expect(answers).toHaveLength(2))
    answers[1]([backendDocument({ filename: 'Current.pdf' })])
    expect(await screen.findByText('Current.pdf')).toBeInTheDocument()
    answers[0]([backendDocument({ filename: 'Stale.pdf' })])
    await new Promise((resolve) => setTimeout(resolve, 0))

    expect(screen.getByText('Current.pdf')).toBeInTheDocument()
    expect(screen.queryByText('Stale.pdf')).not.toBeInTheDocument()
  })
})
