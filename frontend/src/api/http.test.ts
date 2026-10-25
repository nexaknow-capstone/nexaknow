import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { apiGet, apiPostForm, ApiError } from './http'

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

describe('apiPostForm', () => {
  function form() {
    const data = new FormData()
    data.append('owning_department', 'finance')
    return data
  }

  it('sends an authenticated multipart POST and returns the JSON body', async () => {
    const { fetchMock } = respondWith({ status: 201, json: async () => ({ id: 'd1' }) })
    const body = form()

    expect(await apiPostForm('/documents', body, token)).toEqual({ id: 'd1' })
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/documents')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(body)
    expect(init.cache).toBe('no-store')
    const headers = init.headers as Record<string, string>
    expect(headers.Authorization).toBe('Bearer session-token')
    // the browser must set the multipart boundary itself
    expect(Object.keys(headers).map((h) => h.toLowerCase())).not.toContain('content-type')
  })

  it('sends nothing without a token', async () => {
    const { fetchMock } = respondWith({ status: 201 })

    const error = await failure(apiPostForm('/documents', form(), async () => null))

    expect(error.kind).toBe('no-token')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('keeps the backend detail of a failed upload, without putting it in the message', async () => {
    respondWith({ status: 422, json: async () => ({ detail: 'File was blocked by malware scanning' }) })

    const error = await failure(apiPostForm('/documents', form(), token))

    expect(error.status).toBe(422)
    expect(error.detail).toBe('File was blocked by malware scanning')
    expect(error.message).not.toContain('malware')
  })

  it.each([
    ['a validation list', async () => ({ detail: [{ loc: ['body'], msg: 'x' }] })],
    ['an over-long text', async () => ({ detail: 'x'.repeat(201) })],
    ['no detail', async () => ({ error: 'boom' })],
    ['a body that is not JSON', async () => { throw new SyntaxError('<html>') }],
  ])('keeps no detail for %s', async (_case, json) => {
    respondWith({ status: 500, json })

    const error = await failure(apiPostForm('/documents', form(), token))

    expect(error.status).toBe(500)
    expect(error.detail).toBeNull()
  })

  it('reports a network failure without a status', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))

    const error = await failure(apiPostForm('/documents', form(), token))

    expect(error.kind).toBe('network')
  })
})

// GET requests still never read error bodies
it('apiGet keeps no detail from an error body', async () => {
  const { read } = respondWith({ status: 403, json: async () => ({ detail: 'Access denied' }) })

  const error = await failure(apiGet('/documents', token))

  expect(error.detail).toBeNull()
  expect(read).not.toHaveBeenCalled()
})
