import '@testing-library/jest-dom/vitest'
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { Documents } from './Documents'
import { AuthContext, type AuthValue } from '../auth/context'
import {
  EMPLOYEE, MANAGER, NO_INDEX_STATUS, SUPER_ADMIN, backendDocument, documentRequests, renderSignedIn,
  respondWith,
} from './testSupport'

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
    expect(documentRequests(fetchMock)).toHaveLength(2)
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
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })

  it('offers an Employee no upload, sensitivity, delete, recycle bin, restore or purge', async () => {
    respondWith({ status: 200, body: [approved, pending] })

    renderSignedIn(<Documents />, { user: EMPLOYEE })
    await screen.findByText('Handbook.docx')

    expect(screen.queryByRole('heading', { name: 'Upload a document' })).not.toBeInTheDocument()
    expect(
      screen.queryByText(/sensitivity|confidential|internal|recycle bin|restore|purge|delete/i)
    ).not.toBeInTheDocument()
    const buttons = screen.getAllByRole('button').map((b) => b.textContent)
    expect(buttons).toEqual(['Handbook.docx — view details', 'Q3 Budget.pdf — view details'])
  })

  it('offers a Manager the real upload form, and still no simulated operations', async () => {
    respondWith({ status: 200, body: [approved] })

    renderSignedIn(<Documents />)
    await screen.findByText('Handbook.docx')

    expect(screen.getByRole('heading', { name: 'Upload a document' })).toBeInTheDocument()
    expect(
      screen.queryByText(/sensitivity|confidential|recycle bin|restore|purge|delete/i)
    ).not.toBeInTheDocument()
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
    vi.stubGlobal('fetch', vi.fn((url: string) => new Promise((resolve) => {
      if (url === '/api/knowledge/status') {
        resolve({ status: 200, ok: true, headers: new Headers({ 'Content-Type': 'application/json' }), json: async () => NO_INDEX_STATUS })
        return
      }
      answers.push((body) => resolve({
        status: 200,
        ok: true,
        headers: new Headers({ 'Content-Type': 'application/json' }),
        json: async () => body,
      }))
    })))
    const auth = (token: string): AuthValue => ({
      user: MANAGER, signIn: vi.fn(), signOut: vi.fn(), getToken: async () => token,
      refreshUser: async () => {},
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

describe('Documents screen uploads', () => {
  beforeEach(() => vi.unstubAllGlobals())
  afterEach(() => vi.unstubAllGlobals())

  it('refreshes the list from the backend after a successful upload', async () => {
    const uploaded = backendDocument({ filename: 'Fresh.pdf' })
    const fetchMock = respondWith(
      { status: 200, body: [] },
      { status: 201, body: uploaded },
      { status: 200, body: [uploaded] }
    )
    renderSignedIn(<Documents />)
    await screen.findByText('No documents are available to you yet.')

    fireEvent.change(screen.getByLabelText('File'), {
      target: { files: [new File(['%PDF-1.7'], 'Fresh.pdf', { type: 'application/pdf' })] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Upload' }))

    expect(await screen.findByRole('button', { name: /Fresh\.pdf/ })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Uploaded “Fresh.pdf”: Pending approval.')
    expect(documentRequests(fetchMock)).toEqual(['GET /api/documents', 'POST /api/documents', 'GET /api/documents'])
  })
})

describe('Documents screen reviews', () => {
  beforeEach(() => vi.unstubAllGlobals())
  afterEach(() => vi.unstubAllGlobals())

  const decided = (status: string) =>
    backendDocument({ status, reviewed_by: 'user_admin', reviewed_at: '2026-10-16T10:30:00Z' })

  const calls = documentRequests

  function answer(body: unknown) {
    return {
      status: 200,
      ok: true,
      headers: new Headers({ 'Content-Type': 'application/json' }),
      json: async () => body,
    }
  }

  async function openReview() {
    fireEvent.click(await screen.findByRole('button', { name: 'Review Q3 Budget.pdf' }))
    return within(screen.getByRole('dialog'))
  }

  it('offers review only to a Super Admin and only for pending documents', async () => {
    respondWith({ status: 200, body: [pending, approved, rejected] })

    renderSignedIn(<Documents />, { user: SUPER_ADMIN })

    expect(await screen.findAllByRole('button', { name: /^Review / })).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: /Handbook.docx/ }))
    expect(
      within(screen.getByRole('dialog')).queryByRole('button', { name: 'Approve' })
    ).not.toBeInTheDocument()
  })

  it('offers a Manager no review, even for their own pending upload', async () => {
    respondWith({ status: 200, body: [pending] })

    renderSignedIn(<Documents />)
    fireEvent.click(await screen.findByRole('button', { name: /Q3 Budget.pdf/ }))

    expect(screen.queryByRole('button', { name: /^Review / })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Reject' })).not.toBeInTheDocument()
  })

  it('approves, confirms it and reloads the list from the backend', async () => {
    const fetchMock = respondWith(
      { status: 200, body: [pending] },
      { status: 200, body: decided('approved') },
      { status: 200, body: [decided('approved')] }
    )
    renderSignedIn(<Documents />, { user: SUPER_ADMIN })

    fireEvent.click((await openReview()).getByRole('button', { name: 'Approve' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Approved “Q3 Budget.pdf”.')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(await screen.findByText('Approved')).toBeInTheDocument()
    expect(calls(fetchMock)).toEqual([
      'GET /api/documents',
      `POST /api/documents/${pending.id}/approve`,
      'GET /api/documents',
    ])
  })

  // rejection is final, so it takes a second, explicit click
  it('rejects only after confirmation', async () => {
    const fetchMock = respondWith(
      { status: 200, body: [pending] },
      { status: 200, body: decided('rejected') },
      { status: 200, body: [decided('rejected')] }
    )
    renderSignedIn(<Documents />, { user: SUPER_ADMIN })

    const dialog = await openReview()
    fireEvent.click(dialog.getByRole('button', { name: 'Reject' }))
    expect(dialog.getByText('Reject “Q3 Budget.pdf”? This cannot be undone.')).toBeInTheDocument()
    expect(documentRequests(fetchMock)).toHaveLength(1)
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }))
    fireEvent.click(dialog.getByRole('button', { name: 'Reject' }))
    fireEvent.click(dialog.getByRole('button', { name: 'Confirm rejection' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Rejected “Q3 Budget.pdf”.')
    // the reload starts in an effect after the message renders
    await vi.waitFor(() => {
      expect(calls(fetchMock)).toEqual([
        'GET /api/documents',
        `POST /api/documents/${pending.id}/reject`,
        'GET /api/documents',
      ])
    })
  })

  it('sends one decision only and cannot be closed while it is sent', async () => {
    const fetchMock = vi.fn((_url: string, init: RequestInit) =>
      init.method === 'POST' ? new Promise(() => {}) : Promise.resolve(answer([pending]))
    )
    vi.stubGlobal('fetch', fetchMock)
    renderSignedIn(<Documents />, { user: SUPER_ADMIN })

    const dialog = await openReview()
    const approve = dialog.getByRole('button', { name: 'Approve' })
    fireEvent.click(approve)
    fireEvent.click(approve)

    await vi.waitFor(() => {
      expect(dialog.getByRole('button', { name: 'Approving…' })).toBeDisabled()
    })
    expect(dialog.getByRole('button', { name: 'Reject' })).toBeDisabled()
    expect(dialog.getByRole('button', { name: 'Close' })).toBeDisabled()
    expect(calls(fetchMock).filter((call) => call.startsWith('POST'))).toHaveLength(1)
  })

  // another Super Admin decided first: say so and show the current state
  it.each([
    [409, 'This document has already been reviewed. The list has been refreshed.'],
    [404, 'This document no longer exists. The list has been refreshed.'],
  ])('handles a stale document (%i) by reloading the list', async (status, message) => {
    const fetchMock = respondWith(
      { status: 200, body: [pending] },
      { status, body: { detail: 'ignored' } },
      { status: 200, body: [decided('rejected')] }
    )
    renderSignedIn(<Documents />, { user: SUPER_ADMIN })

    fireEvent.click((await openReview()).getByRole('button', { name: 'Approve' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(await screen.findByText('Rejected')).toBeInTheDocument()
    expect(calls(fetchMock)).toHaveLength(3)
  })

  it('explains a refusal in the dialog without reloading', async () => {
    const fetchMock = respondWith({ status: 200, body: [pending] }, { status: 403 })
    renderSignedIn(<Documents />, { user: SUPER_ADMIN })

    const dialog = await openReview()
    fireEvent.click(dialog.getByRole('button', { name: 'Approve' }))

    expect(await dialog.findByRole('alert')).toHaveTextContent(
      'Only a Super Admin can approve or reject documents.'
    )
    expect(dialog.getByRole('button', { name: 'Approve' })).toBeEnabled()
    expect(documentRequests(fetchMock)).toHaveLength(2)
  })

  it('asks to sign in again when the session has expired', async () => {
    respondWith({ status: 200, body: [pending] }, { status: 401 })
    const auth = renderSignedIn(<Documents />, { user: SUPER_ADMIN })

    const dialog = await openReview()
    fireEvent.click(dialog.getByRole('button', { name: 'Approve' }))
    fireEvent.click(await dialog.findByRole('button', { name: 'Sign in again' }))

    expect(auth.signOut).toHaveBeenCalled()
  })

  it('reports an unreachable server without claiming anything changed', async () => {
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => {
      if (init.method === 'POST') throw new TypeError('Failed to fetch')
      return answer([pending])
    }))
    renderSignedIn(<Documents />, { user: SUPER_ADMIN })

    const dialog = await openReview()
    fireEvent.click(dialog.getByRole('button', { name: 'Approve' }))

    expect(await dialog.findByRole('alert')).toHaveTextContent(
      'Could not reach the server. Check the documents list before trying again.'
    )
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })
})

// whether approved documents are available to the Copilot (docs/decisions/0022)
describe('Documents screen Copilot availability', () => {
  beforeEach(() => vi.unstubAllGlobals())
  afterEach(() => vi.unstubAllGlobals())

  const ready = backendDocument({ id: '0b6d5c1e-8f2a-4c3b-9d4e-5f6a7b8c9d0e', filename: 'Ready.pdf', status: 'approved' })
  const scanned = backendDocument({ id: '9a1b2c3d-4e5f-4a6b-8c7d-0e1f2a3b4c5d', filename: 'Scan.pdf', status: 'approved' })

  function backend(index: unknown, extra: Record<string, () => unknown> = {}) {
    const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
      const key = `${init.method} ${url}`
      const body =
        key === 'GET /api/documents' ? [ready, scanned, pending]
          : key === 'GET /api/knowledge/status' ? index
            : extra[key]?.()
      if (body === undefined) throw new Error(`unexpected ${key}`)
      return { status: 200, ok: true, headers: new Headers({ 'Content-Type': 'application/json' }), json: async () => body }
    })
    vi.stubGlobal('fetch', fetchMock)
    return fetchMock
  }

  const index = {
    provider_configured: true,
    documents: [
      { document_id: ready.id, state: 'indexed', problem: null },
      { document_id: scanned.id, state: 'not_indexable', problem: 'no_text' },
    ],
  }

  it('says which approved documents the Copilot can use, with a safe reason when not', async () => {
    backend(index)

    renderSignedIn(<Documents />, { user: EMPLOYEE })

    expect(await screen.findByText('Available to the Copilot')).toBeInTheDocument()
    expect(screen.getByText(/Not available to the Copilot: it contains no readable text/)).toBeInTheDocument()
    // nothing is said about documents that are not approved
    expect(screen.getAllByText(/Copilot/)).toHaveLength(2)
  })

  it('explains that documents wait while no AI provider is configured', async () => {
    backend({ provider_configured: false, documents: [] })

    renderSignedIn(<Documents />, { user: EMPLOYEE })

    expect(await screen.findAllByText('Waiting: the AI provider is not configured yet')).toHaveLength(2)
  })

  it('still lists the documents when the availability cannot be loaded', async () => {
    backend({ unexpected: true })

    renderSignedIn(<Documents />, { user: EMPLOYEE })

    expect(await screen.findByText('Ready.pdf')).toBeInTheDocument()
    expect(screen.queryByText(/Copilot/)).not.toBeInTheDocument()
  })

  it('lets a Super Admin queue a document again', async () => {
    const fetchMock = backend(index, {
      [`POST /api/knowledge/documents/${scanned.id}/reindex`]: () => ({ document_id: scanned.id, state: 'queued', problem: null }),
    })
    renderSignedIn(<Documents />, { user: SUPER_ADMIN })

    fireEvent.click(await screen.findByRole('button', { name: /Scan\.pdf/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Prepare for the Copilot again' }))

    expect(await screen.findByRole('status')).toHaveTextContent('“Scan.pdf” will be prepared for the Copilot again.')
    const posts = (fetchMock.mock.calls as unknown as [string, RequestInit][]).filter(([, i]) => i.method === 'POST')
    expect(posts.map(([url]) => url)).toEqual([`/api/knowledge/documents/${scanned.id}/reindex`])
  })

  it('offers no reindexing to anyone but a Super Admin', async () => {
    backend(index)
    renderSignedIn(<Documents />, { user: MANAGER })

    fireEvent.click(await screen.findByRole('button', { name: /Scan\.pdf/ }))

    expect(screen.getByRole('dialog')).toHaveTextContent('Not available to the Copilot')
    expect(screen.queryByRole('button', { name: 'Prepare for the Copilot again' })).not.toBeInTheDocument()
  })
})
