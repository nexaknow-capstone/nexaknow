import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { apiGet, ApiError } from './http'

const token = async () => 'session-token'

type FakeResponse = {
  status: number
  contentType?: string
  json?: () => Promise<unknown>
}

// a stand-in for the browser's fetch: no real backend, no credentials
function respondWith({ status, contentType = 'application/json', json }: FakeResponse) {
  const read = vi.fn(json ?? (async () => ({})))
  const fetchMock = vi.fn(async () => ({
    status,
    ok: status >= 200 && status < 300,
    headers: new Headers({ 'Content-Type': contentType }),
    json: read,
  }))
  vi.stubGlobal('fetch', fetchMock)
  return { fetchMock, read }
}

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  const error = await promise.then(
    () => { throw new Error('expected the request to fail') },
    (caught: unknown) => caught
  )
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('apiGet', () => {
  it('sends an authenticated GET to the /api path and returns the JSON body', async () => {
    const { fetchMock } = respondWith({ status: 200, json: async () => [{ id: 'd1' }] })

    const body = await apiGet('/documents', token)

    expect(body).toEqual([{ id: 'd1' }])
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/documents')
    expect(init.method).toBe('GET')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer session-token')
    expect(init.cache).toBe('no-store')
  })

  it('asks Clerk for a fresh token on every request', async () => {
    respondWith({ status: 200 })
    const getToken = vi.fn(token)

    await apiGet('/documents', getToken)
    await apiGet('/documents', getToken)

    expect(getToken).toHaveBeenCalledTimes(2)
  })

  // The security-relevant ones.

  it.each([null, ''])('sends nothing without a token (%j)', async (missing) => {
    const { fetchMock } = respondWith({ status: 200 })

    const error = await failure(apiGet('/documents', async () => missing))

    expect(error.kind).toBe('no-token')
    expect(error.status).toBeNull()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it.each([401, 403])('keeps the %i status and does not read the error body', async (status) => {
    const { read } = respondWith({ status, json: async () => ({ detail: 'Access denied' }) })

    const error = await failure(apiGet('/documents', token))

    expect(error.kind).toBe('http')
    expect(error.status).toBe(status)
    expect(read).not.toHaveBeenCalled()
  })

  it('reports a server error with its status', async () => {
    respondWith({ status: 500 })

    const error = await failure(apiGet('/documents', token))

    expect(error.kind).toBe('http')
    expect(error.status).toBe(500)
  })

  it('reports a success response whose body is not valid JSON', async () => {
    respondWith({ status: 200, json: async () => { throw new SyntaxError('Unexpected token <') } })

    const error = await failure(apiGet('/documents', token))

    expect(error.kind).toBe('invalid-response')
    expect(error.status).toBe(200)
  })

  it('reports a success response that is not JSON at all, without parsing it', async () => {
    // e.g. the app's own HTML page when /api is not routed to the backend
    const { read } = respondWith({ status: 200, contentType: 'text/html' })

    const error = await failure(apiGet('/documents', token))

    expect(error.kind).toBe('invalid-response')
    expect(read).not.toHaveBeenCalled()
  })

  it('reports a network failure without a status', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))

    const error = await failure(apiGet('/documents', token))

    expect(error.kind).toBe('network')
    expect(error.status).toBeNull()
  })

  it('never puts the token in an error message', async () => {
    respondWith({ status: 401 })

    const error = await failure(apiGet('/documents', token))

    expect(error.message).not.toContain('session-token')
  })

  it('refuses a path without a leading slash and sends nothing', async () => {
    const { fetchMock } = respondWith({ status: 200 })

    await expect(apiGet('documents', token)).rejects.toThrow(/start with/)
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
