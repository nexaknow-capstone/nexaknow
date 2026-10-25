import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { listUsers, provisionUser, setUserAccess, setUserJobTitle, setUserStatus } from './users'

const token = async () => 'session-token'
const ROW = {
  id: 'user_2abc', role: 'manager', department: 'finance', job_title: null, active: true,
  name: 'Mainul Fahim', email: 'fahim@example.com',
}

// the real http client runs; only the browser's fetch is replaced
function respondWith(status: number, body: unknown) {
  const fetchMock = vi.fn(async () => ({
    status,
    ok: status >= 200 && status < 300,
    headers: new Headers({ 'Content-Type': 'application/json' }),
    json: async () => body,
  }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function sent(fetchMock: ReturnType<typeof respondWith>) {
  return fetchMock.mock.calls[0] as unknown as [string, RequestInit]
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('listUsers', () => {
  it('reads GET /identity/users and keeps only known fields', async () => {
    const fetchMock = respondWith(200, [{ ...ROW, extra: 'ignored' }])

    const users = await listUsers(token)

    expect(sent(fetchMock)[0]).toBe('/api/identity/users')
    expect(users).toEqual([{
      id: 'user_2abc', role: 'manager', department: 'finance', jobTitle: null, active: true,
      name: 'Mainul Fahim', email: 'fahim@example.com',
    }])
  })

  it('keeps unknown names as null rather than inventing them', async () => {
    respondWith(200, [{ ...ROW, name: null, email: null }])

    const [user] = await listUsers(token)

    expect(user.name).toBeNull()
    expect(user.email).toBeNull()
  })

  it.each([
    ['a body that is not a list', { users: [] }],
    ['an unknown role', [{ ...ROW, role: 'owner' }]],
    ['a missing department', [{ ...ROW, department: '' }]],
    ['a name that is not text', [{ ...ROW, name: 5 }]],
    ['a missing status', [{ ...ROW, active: undefined }]],
    ['a status that is not a boolean', [{ ...ROW, active: 'false' }]],
  ])('rejects %s', async (_case, body) => {
    respondWith(200, body)

    await expect(listUsers(token)).rejects.toMatchObject({ kind: 'invalid-response' })
  })
})

describe('changes', () => {
  it('PUTs role and department to the access endpoint', async () => {
    const fetchMock = respondWith(200, { ...ROW, role: 'employee', name: undefined, email: undefined })

    const saved = await setUserAccess(token, 'user_2abc', 'employee', 'hr')

    const [url, init] = sent(fetchMock)
    expect(url).toBe('/api/identity/users/user_2abc/access')
    expect(init.method).toBe('PUT')
    expect(JSON.parse(init.body as string)).toEqual({ role: 'employee', department: 'hr' })
    expect(saved.role).toBe('employee')
  })

  it('PUTs a job title for another user', async () => {
    const fetchMock = respondWith(200, { ...ROW, job_title: 'Lead' })

    await setUserJobTitle(token, 'user_2abc', 'Lead')

    expect(sent(fetchMock)[0]).toBe('/api/identity/users/user_2abc/job-title')
  })

  it('POSTs a new user to provisioning', async () => {
    const fetchMock = respondWith(201, { ...ROW, role: 'employee' })

    await provisionUser(token, { userId: 'user_2new', role: 'employee', department: 'hr' })

    const [url, init] = sent(fetchMock)
    expect(url).toBe('/api/identity/users')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body as string)).toEqual({ user_id: 'user_2new', role: 'employee', department: 'hr' })
  })

  it('PUTs the account status for another user (offboarding)', async () => {
    const fetchMock = respondWith(200, { ...ROW, active: false, name: undefined, email: undefined })

    const saved = await setUserStatus(token, 'user_2abc', false)

    const [url, init] = sent(fetchMock)
    expect(url).toBe('/api/identity/users/user_2abc/status')
    expect(init.method).toBe('PUT')
    expect(JSON.parse(init.body as string)).toEqual({ active: false })
    expect(saved.active).toBe(false)
  })

  it('never puts a crafted id into the status path', async () => {
    const fetchMock = respondWith(200, ROW)

    await expect(setUserStatus(token, 'user_2abc/../x', false)).rejects.toBeTruthy()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('never puts a crafted id into the path', async () => {
    const fetchMock = respondWith(200, ROW)

    await expect(setUserAccess(token, '../documents', 'employee', 'hr')).rejects.toBeTruthy()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('keeps the backend detail for translation', async () => {
    respondWith(409, { detail: 'The last Super Admin cannot be demoted' })

    await expect(setUserAccess(token, 'user_2abc', 'employee', 'it')).rejects.toMatchObject({
      status: 409, detail: 'The last Super Admin cannot be demoted',
    })
  })
})
