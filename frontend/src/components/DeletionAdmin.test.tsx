import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { DeletionAdmin } from './DeletionAdmin'
import { SUPER_ADMIN, renderSignedIn } from '../screens/testSupport'

const ID = '6eaf0a18-7d4d-42ed-8228-3fad93da169d'
const RID = '9a1b2c3d-4e5f-4a6b-8c7d-0e1f2a3b4c5d'
const DOC = {
  id: ID, filename: 'Q3.pdf', content_type: 'application/pdf', size_bytes: 10,
  owning_department: 'finance', uploaded_by: 'user_m', uploaded_at: '2026-10-15T09:00:00Z',
  status: 'approved', reviewed_by: null, reviewed_at: null,
}
const DELETED = {
  ...DOC, deleted_at: '2026-10-20T09:00:00Z', deletion_source: 'direct',
  purge_after: '2026-11-19T09:00:00Z', purge_state: 'scheduled', purge_requested_at: null,
  purge_attempts: 0, last_purge_attempt_at: null, last_purge_error: null,
  next_purge_run_at: '2026-10-26T15:00:00Z',
}
const REQUEST = {
  id: RID, document_id: ID, status: 'pending', requested_at: '2026-10-25T09:00:00Z',
  decided_at: null, reason: 'Replaced by 2027 budget', requested_by: 'user_manager', filename: 'Q3.pdf',
}

function json(status: number, body: unknown) {
  return { status, ok: status >= 200 && status < 300, headers: new Headers({ 'Content-Type': 'application/json' }), json: async () => body }
}

function backend(handlers: Record<string, () => ReturnType<typeof json>>) {
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    const handler = handlers[`${init.method} ${url}`]
    if (!handler) throw new Error(`unexpected ${init.method} ${url}`)
    return handler()
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('DeletionAdmin', () => {
  it('shows pending requests with their reason and approves through the backend', async () => {
    const fetchMock = backend({
      'GET /api/documents/deletion-requests': () => json(200, [REQUEST]),
      'GET /api/documents/deleted': () => json(200, []),
      [`POST /api/documents/deletion-requests/${RID}/approve`]: () => json(200, DOC),
    })
    renderSignedIn(<DeletionAdmin onChanged={vi.fn()} />, { user: SUPER_ADMIN })

    expect(await screen.findByText('Reason: Replaced by 2027 budget')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Approve deletion' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Deleted “Q3.pdf” as requested.')
    expect((fetchMock.mock.calls as unknown as [string, RequestInit][]).some(([u, i]) =>
      u.endsWith('/approve') && i.method === 'POST')).toBe(true)
  })

  it('shows a failed purge with a safe reason, its attempts and the next retry, and no restore', async () => {
    backend({
      'GET /api/documents/deletion-requests': () => json(200, []),
      'GET /api/documents/deleted': () => json(200, [{
        ...DELETED, purge_state: 'failed', purge_attempts: 2,
        last_purge_attempt_at: '2026-10-25T15:00:00Z', last_purge_error: 'storage_unavailable',
      }]),
    })
    renderSignedIn(<DeletionAdmin onChanged={vi.fn()} />, { user: SUPER_ADMIN })

    expect(await screen.findByText('Permanent deletion failed — will retry')).toBeInTheDocument()
    expect(screen.getByText('Storage was not reachable')).toBeInTheDocument()
    expect(screen.getByText(/^2, last/)).toBeInTheDocument()
    expect(screen.getByText('Next retry:')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Restore' })).not.toBeInTheDocument()
  })

  it('never reports a permanent deletion as done when the backend says it failed', async () => {
    backend({
      'GET /api/documents/deletion-requests': () => json(200, []),
      'GET /api/documents/deleted': () => json(200, [DELETED]),
      [`POST /api/documents/${ID}/purge`]: () => json(202, { document_id: ID, status: 'failed' }),
    })
    renderSignedIn(<DeletionAdmin onChanged={vi.fn()} />, { user: SUPER_ADMIN })

    fireEvent.click(await screen.findByRole('button', { name: 'Delete permanently now' }))
    expect(screen.getByRole('button', { name: 'Confirm permanent deletion' })).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Reason for deleting permanently now'), { target: { value: 'Legal' } })
    fireEvent.click(screen.getByRole('button', { name: 'Confirm permanent deletion' }))

    const status = await screen.findByRole('status')
    expect(status).toHaveTextContent('did not complete. It will be retried at the next daily run.')
    expect(status).not.toHaveTextContent('was permanently deleted')
  })

  it('restores a scheduled document', async () => {
    backend({
      'GET /api/documents/deletion-requests': () => json(200, []),
      'GET /api/documents/deleted': () => json(200, [DELETED]),
      [`POST /api/documents/${ID}/restore`]: () => json(200, DOC),
    })
    renderSignedIn(<DeletionAdmin onChanged={vi.fn()} />, { user: SUPER_ADMIN })

    fireEvent.click(await screen.findByRole('button', { name: 'Restore' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Restored “Q3.pdf” with its original status and access rules.')
  })
})
