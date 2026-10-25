import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { getMyProfile, setMyJobTitle, type Profile } from './profile'
import { ApiError } from './http'

const token = async () => 'session-token'
const ME = { id: 'user_2abcDEF', role: 'super_admin', department: 'it', job_title: null }
const PROFILE: Profile = { id: 'user_2abcDEF', role: 'super_admin', department: 'it', jobTitle: null }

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

describe('getMyProfile', () => {
  it('reads GET /identity/me with the Clerk token and keeps only known fields', async () => {
    const fetchMock = respondWith(200, { ...ME, job_title: 'CEO', extra: 'ignored' })

    const profile = await getMyProfile(token)

    expect(profile).toEqual({ ...PROFILE, jobTitle: 'CEO' })
    const [url, init] = sent(fetchMock)
    expect(url).toBe('/api/identity/me')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer session-token')
  })

  it.each([
    ['an unknown role', { ...ME, role: 'auditor' }],
    ['a user id that cannot be a Clerk id', { ...ME, id: '../documents' }],
    ['a missing department', { ...ME, department: '' }],
    ['a title that is not text', { ...ME, job_title: 5 }],
  ])('rejects a response with %s', async (_case, body) => {
    respondWith(200, body)

    await expect(getMyProfile(token)).rejects.toMatchObject({ kind: 'invalid-response' })
  })
})

describe('setMyJobTitle', () => {
  it('PUTs the title as JSON to the id from /identity/me', async () => {
    const fetchMock = respondWith(200, { ...ME, job_title: 'CEO' })

    const saved = await setMyJobTitle(token, PROFILE, 'CEO')

    const [url, init] = sent(fetchMock)
    expect(url).toBe('/api/identity/users/user_2abcDEF/job-title')
    expect(init.method).toBe('PUT')
    expect(JSON.parse(init.body as string)).toEqual({ job_title: 'CEO' })
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/json')
    expect(saved.jobTitle).toBe('CEO')
  })

  it('sends null to remove the title', async () => {
    const fetchMock = respondWith(200, ME)

    await setMyJobTitle(token, PROFILE, null)

    expect(JSON.parse(sent(fetchMock)[1].body as string)).toEqual({ job_title: null })
  })

  it('sends nothing for an id that is not a Clerk user id', async () => {
    const fetchMock = respondWith(200, ME)

    await expect(setMyJobTitle(token, { ...PROFILE, id: '../../documents' }, 'CEO')).rejects.toBeInstanceOf(ApiError)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('rejects an answer about another user', async () => {
    respondWith(200, { ...ME, id: 'user_someoneElse' })

    await expect(setMyJobTitle(token, PROFILE, 'CEO')).rejects.toMatchObject({ kind: 'invalid-response' })
  })

  it('keeps the backend validation message for the screen to translate', async () => {
    respondWith(422, { detail: 'Job title is too long' })

    await expect(setMyJobTitle(token, PROFILE, 'x')).rejects.toMatchObject({
      status: 422,
      detail: 'Job title is too long',
    })
  })
})
