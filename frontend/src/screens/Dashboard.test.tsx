import '@testing-library/jest-dom/vitest'
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { screen, within } from '@testing-library/react'
import { Dashboard } from './Dashboard'
import type { User } from '../auth/context'
import { MANAGER, backendDocument, renderSignedIn, respondWith } from './testSupport'

const ADMIN: User = { ...MANAGER, name: 'Alex Chen', role: 'super_admin', department: 'it' }

// two pending, one approved, one rejected, newest first as the backend sends
const documents = [
  backendDocument({ id: 'a0000000-0000-4000-8000-000000000001', filename: 'One.pdf' }),
  backendDocument({ id: 'a0000000-0000-4000-8000-000000000002', filename: 'Two.pdf' }),
  backendDocument({ id: 'a0000000-0000-4000-8000-000000000003', filename: 'Three.pdf', status: 'approved' }),
  backendDocument({ id: 'a0000000-0000-4000-8000-000000000004', filename: 'Four.pdf', status: 'rejected' }),
]

// the figure under a statistic's label, looked up inside the statistics grid
// only, since "Pending approval" etc. also appear as statuses in the table
function stat(label: string): string | null | undefined {
  const grid = document.querySelector('dl') as HTMLElement
  return within(grid).getByText(label).nextElementSibling?.textContent
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('Dashboard', () => {
  it('counts the documents by the three real statuses', async () => {
    respondWith({ status: 200, body: documents })

    renderSignedIn(<Dashboard onNavigate={vi.fn()} />)
    await screen.findByText('Recently added')

    expect(stat('Documents you can access')).toBe('4')
    expect(stat('Pending approval')).toBe('2')
    expect(stat('Approved')).toBe('1')
    expect(stat('Rejected')).toBe('1')
  })

  it('uses the Clerk token for the real documents API', async () => {
    const fetchMock = respondWith({ status: 200, body: [] })

    const auth = renderSignedIn(<Dashboard onNavigate={vi.fn()} />)
    await screen.findByText('No documents to show yet.')

    expect(auth.getToken).toHaveBeenCalled()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/documents')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer session-token')
  })

  it('lists the most recent documents without showing Clerk ids as names', async () => {
    respondWith({ status: 200, body: documents })

    renderSignedIn(<Dashboard onNavigate={vi.fn()} />)

    expect(await screen.findByText('One.pdf')).toBeInTheDocument()
    expect(screen.getByText('Four.pdf')).toBeInTheDocument()
    expect(screen.queryByText(/clerk_id/)).not.toBeInTheDocument()
    expect(screen.queryByText(/added by/i)).not.toBeInTheDocument()
  })

  it('shows no sensitivity, processing or upload figures for an admin', async () => {
    respondWith({ status: 200, body: documents })

    renderSignedIn(<Dashboard onNavigate={vi.fn()} />, { user: ADMIN })
    await screen.findByText('Recently added')

    expect(screen.queryByText(/confidential|sensitivity|pending processing|upload a document/i))
      .not.toBeInTheDocument()
  })

  it('shows an error instead of counts when the API fails', async () => {
    respondWith({ status: 500 })

    renderSignedIn(<Dashboard onNavigate={vi.fn()} />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load documents.')
    expect(screen.queryByText('Documents you can access')).not.toBeInTheDocument()
    expect(screen.queryByText('Recently added')).not.toBeInTheDocument()
    expect(screen.queryByText(/Employee Handbook|Q3 Budget Report/)).not.toBeInTheDocument()
  })
})
