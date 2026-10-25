import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { AccountDisabled, fetchCurrentUser, UserNotProvisioned } from './currentUser'

const identity = { name: 'Alex Chen', email: 'alex@nexaknow.demo' }
const token = async () => 'session-token'

function respondWith(status: number, body?: unknown) {
  const fetchMock = vi.fn(async () => ({
    status,
    ok: status >= 200 && status < 300,
    json: async () => body,
  }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('fetchCurrentUser', () => {
  it('takes role and department from the backend, name and email from Clerk', async () => {
    respondWith(200, { id: 'u1', role: 'manager', department: 'Finance' })
    const user = await fetchCurrentUser(identity, token)
    expect(user).toEqual({
      name: 'Alex Chen',
      email: 'alex@nexaknow.demo',
      role: 'manager',
      department: 'Finance',
      jobTitle: null,
    })
  })

  it('takes the job title from the backend, never from Clerk', async () => {
    respondWith(200, { id: 'u1', role: 'super_admin', department: 'it', job_title: 'CEO' })
    const user = await fetchCurrentUser(identity, token)
    expect(user.jobTitle).toBe('CEO')
    expect(user.role).toBe('super_admin')
  })

  it.each([null, '', '   ', 42, undefined])(
    'treats a missing or unusable job title (%j) as none',
    async (jobTitle) => {
      respondWith(200, { id: 'u1', role: 'employee', department: 'it', job_title: jobTitle })
      const user = await fetchCurrentUser(identity, token)
      expect(user.jobTitle).toBeNull()
    }
  )

  it('calls the relative /api path with the Clerk bearer token', async () => {
    const fetchMock = respondWith(200, { id: 'u1', role: 'employee', department: 'IT' })
    await fetchCurrentUser(identity, token)
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/identity/me')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer session-token')
    expect(init.cache).toBe('no-store')
  })

  // The security-relevant ones.

  it('throws UserNotProvisioned on 403 rather than defaulting to employee', async () => {
    respondWith(403, { detail: 'User not provisioned' })
    await expect(fetchCurrentUser(identity, token)).rejects.toBeInstanceOf(UserNotProvisioned)
  })

  it('throws AccountDisabled when the backend says the account is disabled', async () => {
    respondWith(403, { detail: 'Account disabled' })
    await expect(fetchCurrentUser(identity, token)).rejects.toBeInstanceOf(AccountDisabled)
  })

  it('treats a 403 without a readable body as not provisioned, never as signed in', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ status: 403, ok: false, json: async () => { throw new Error('no body') } })))
    await expect(fetchCurrentUser(identity, token)).rejects.toBeInstanceOf(UserNotProvisioned)
  })

  it('falls back to the least privileged role when the backend sends one we do not know', async () => {
    respondWith(200, { id: 'u1', role: 'auditor', department: 'Legal' })
    const user = await fetchCurrentUser(identity, token)
    expect(user.role).toBe('employee')
  })

  it('never silently promotes: an empty role is employee, not super_admin', async () => {
    respondWith(200, { id: 'u1', role: '', department: 'IT' })
    const user = await fetchCurrentUser(identity, token)
    expect(user.role).toBe('employee')
  })

  it('surfaces other failures instead of returning a user', async () => {
    respondWith(500)
    await expect(fetchCurrentUser(identity, token)).rejects.toThrow(/500/)
  })
})
