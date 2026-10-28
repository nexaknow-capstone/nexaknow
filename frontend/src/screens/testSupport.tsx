import { vi } from 'vitest'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { AuthContext, type AuthValue, type User } from '../auth/context'

// shared by the Documents and Dashboard screen tests

export const MANAGER: User = {
  name: 'Priya Nair',
  email: 'priya@nexaknow.demo',
  role: 'manager',
  department: 'finance',
  jobTitle: null,
}

export const EMPLOYEE: User = {
  name: 'Sam Okafor',
  email: 'sam@nexaknow.demo',
  role: 'employee',
  department: 'finance',
  jobTitle: null,
}

export const SUPER_ADMIN: User = {
  name: 'Alex Chen',
  email: 'alex@nexaknow.demo',
  role: 'super_admin',
  department: 'it',
  jobTitle: 'CEO',
}

/** One document exactly as the backend's GET /documents serializes it. */
export function backendDocument(overrides: Record<string, unknown> = {}) {
  return {
    id: '6eaf0a18-7d4d-42ed-8228-3fad93da169d',
    filename: 'Q3 Budget.pdf',
    content_type: 'application/pdf',
    size_bytes: 2048,
    owning_department: 'finance',
    uploaded_by: 'user_manager_clerk_id',
    uploaded_at: '2026-10-15T09:00:00Z',
    status: 'pending_approval',
    reviewed_by: null,
    reviewed_at: null,
    ...overrides,
  }
}

// the Documents screen also asks whether documents are available to the
// Copilot; that side request gets this neutral answer and does not consume
// the queued responses, so tests keep describing the documents calls in order
export const NO_INDEX_STATUS = { provider_configured: true, documents: [] }

/** The requests a test made, as "METHOD /path", without the Copilot side request. */
export function documentRequests(fetchMock: { mock: { calls: unknown[] } }): string[] {
  return (fetchMock.mock.calls as unknown as [string, RequestInit][])
    .filter(([url]) => url !== '/api/knowledge/status')
    .map(([url, init]) => `${init.method} ${url}`)
}

/** Replaces only the browser's fetch; the real adapter and apiGet run. */
export function respondWith(...responses: Array<{ status: number; body?: unknown }>) {
  const queue = [...responses]
  const fetchMock = vi.fn(async (url?: string) => {
    const { status, body } =
      url === '/api/knowledge/status'
        ? { status: 200, body: NO_INDEX_STATUS }
        : queue.length > 1 ? queue.shift()! : queue[0]
    return {
      status,
      ok: status >= 200 && status < 300,
      headers: new Headers({ 'Content-Type': 'application/json' }),
      json: async () => body,
    }
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

export function renderSignedIn(
  ui: ReactElement,
  { user = MANAGER, token = 'session-token' as string | null } = {}
) {
  const auth: AuthValue = {
    user,
    signIn: vi.fn(),
    signOut: vi.fn(),
    getToken: vi.fn(async () => token),
    refreshUser: vi.fn(async () => {}),
  }
  render(<AuthContext.Provider value={auth}>{ui}</AuthContext.Provider>)
  return auth
}
