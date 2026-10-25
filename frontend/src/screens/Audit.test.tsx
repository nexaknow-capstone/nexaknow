import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen, within } from '@testing-library/react'
import { Audit } from './Audit'
import { SUPER_ADMIN, renderSignedIn, respondWith } from './testSupport'

function stored(overrides: Record<string, unknown> = {}) {
  return {
    id: '3f2b8c1e-5d4a-4b6c-8e7f-9a0b1c2d3e4f',
    occurred_at: '2026-10-22T09:02:00Z',
    actor_id: 'user_2abcDEF',
    action: 'document.approve',
    outcome: 'success',
    target_id: '6eaf0a18-7d4d-42ed-8228-3fad93da169d',
    ...overrides,
  }
}

const denied = stored({
  id: '9a1b2c3d-4e5f-4a6b-8c7d-0e1f2a3b4c5d',
  occurred_at: '2026-10-22T09:05:00Z',
  actor_id: 'user_2employee',
  action: 'audit.read',
  outcome: 'denied',
  target_id: null,
})

function urls(fetchMock: ReturnType<typeof respondWith>) {
  return (fetchMock.mock.calls as unknown as [string][]).map(([url]) => url)
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('Audit screen', () => {
  it('shows a loading state, then the real events as stored', async () => {
    respondWith({ status: 200, body: [denied, stored()] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(screen.getByText('Loading audit log…')).toBeInTheDocument()
    const rows = await screen.findAllByRole('row')
    expect(rows).toHaveLength(3) // header + 2 events
    const first = within(rows[1])
    expect(first.getByText('Audit log read')).toBeInTheDocument()
    expect(first.getByText('Denied')).toBeInTheDocument()
    expect(first.getByText('user_2employee')).toBeInTheDocument()
    expect(first.getByText('—')).toBeInTheDocument()
    expect(rows[1].querySelector('time')).toHaveAttribute('dateTime', '2026-10-22T09:05:00Z')
    const second = within(rows[2])
    expect(second.getByText('Document approved')).toBeInTheDocument()
    expect(second.getByText('document.approve')).toBeInTheDocument()
    expect(second.getByText('Success')).toBeInTheDocument()
    expect(second.getByText('6eaf0a18-7d4d-42ed-8228-3fad93da169d')).toBeInTheDocument()
  })

  // nothing the backend does not store is shown or invented
  it('shows no names, emails, roles at the time or invented details', async () => {
    respondWith({ status: 200, body: [stored()] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })
    await screen.findAllByRole('row')

    expect(screen.queryByText(/Alex Chen|Sam Okafor|Priya Nair|@nexaknow/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Role at time/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /View/ })).not.toBeInTheDocument()
  })

  it('shows an action it has no label for by its stored name', async () => {
    respondWith({ status: 200, body: [stored({ action: 'document.archive' })] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByText('document.archive')).toBeInTheDocument()
  })

  // a purge that will be retried is recorded as failed (docs/decisions/0020)
  it('shows failed outcomes', async () => {
    respondWith({ status: 200, body: [stored({ action: 'document.purge', outcome: 'failed' })] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const row = (await screen.findAllByRole('row'))[1]
    expect(within(row).getByText('Failed')).toBeInTheDocument()
    expect(within(row).getByText('Document permanently deleted')).toBeInTheDocument()
  })

  it('asks the backend again when a filter changes', async () => {
    const fetchMock = respondWith(
      { status: 200, body: [denied, stored()] },
      { status: 200, body: [denied] },
      { status: 200, body: [denied] }
    )
    renderSignedIn(<Audit />, { user: SUPER_ADMIN })
    await screen.findAllByRole('row')

    fireEvent.change(screen.getByLabelText('Outcome'), { target: { value: 'denied' } })
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2))
    fireEvent.change(screen.getByLabelText('Action'), { target: { value: 'audit.read' } })

    await vi.waitFor(() => {
      expect(urls(fetchMock)).toEqual([
        '/api/audit/events',
        '/api/audit/events?outcome=denied',
        '/api/audit/events?action=audit.read&outcome=denied',
      ])
    })
    expect(await screen.findAllByRole('row')).toHaveLength(2)
  })

  it('offers only the outcomes the backend records', async () => {
    respondWith({ status: 200, body: [] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const options = within(screen.getByLabelText('Outcome')).getAllByRole('option')
    expect(options.map((o) => o.textContent)).toEqual(['All outcomes', 'Success', 'Denied', 'Failed'])
  })

  it('says when nothing has been recorded, and when filters match nothing', async () => {
    respondWith({ status: 200, body: [] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByText('No events have been recorded yet.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Outcome'), { target: { value: 'denied' } })
    expect(await screen.findByText('No events match those filters.')).toBeInTheDocument()
  })

  it('says when only the newest 200 events are shown', async () => {
    const events = Array.from({ length: 200 }, (_, i) =>
      stored({ id: `3f2b8c1e-5d4a-4b6c-8e7f-${String(i).padStart(12, '0')}` })
    )
    respondWith({ status: 200, body: events })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByText(/Showing the newest 200 events/)).toBeInTheDocument()
  })

  it('shows an error and no events when the backend fails, then retries', async () => {
    const fetchMock = respondWith({ status: 500 }, { status: 200, body: [stored()] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the audit log.')
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Document approved')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('says access is denied on 403 and offers no retry', async () => {
    respondWith({ status: 403, body: { detail: 'Audit access not allowed' } })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('You do not have access to the audit log.')
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })

  it('asks to sign in again on 401', async () => {
    respondWith({ status: 401 })
    const auth = renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    fireEvent.click(await screen.findByRole('button', { name: 'Sign in again' }))

    expect(auth.signOut).toHaveBeenCalled()
  })

  it('shows an error for a malformed response rather than partial data', async () => {
    respondWith({ status: 200, body: [stored(), stored({ outcome: 'maybe' })] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the audit log.')
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})
