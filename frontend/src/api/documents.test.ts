import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { listDocuments, reviewDocument, uploadDocument } from './documents'
import { ApiError } from './http'

const token = async () => 'session-token'

// one item exactly as the backend's DocumentResponse serializes it
const pending = {
  id: '6eaf0a18-7d4d-42ed-8228-3fad93da169d',
  filename: 'Q3 Budget.pdf',
  content_type: 'application/pdf',
  size_bytes: 2048,
  owning_department: 'finance',
  uploaded_by: 'user_manager',
  uploaded_at: '2026-10-15T09:00:00Z',
  status: 'pending_approval',
  reviewed_by: null,
  reviewed_at: null,
}
const approved = {
  ...pending,
  id: '0b6d5c1e-8f2a-4c3b-9d4e-5f6a7b8c9d0e',
  filename: 'Handbook.docx',
  status: 'approved',
  uploaded_by: 'user_admin',
  reviewed_by: 'user_admin',
  reviewed_at: '2026-10-16T10:30:00Z',
}

// the real apiGet runs; only the browser's fetch is replaced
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

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  const error = await promise.then(
    () => { throw new Error('expected listDocuments to fail') },
    (caught: unknown) => caught
  )
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('listDocuments', () => {
  it('converts the backend response to frontend naming, keeping its order', async () => {
    respondWith(200, [approved, pending])

    const documents = await listDocuments(token)

    expect(documents).toEqual([
      {
        id: '0b6d5c1e-8f2a-4c3b-9d4e-5f6a7b8c9d0e',
        filename: 'Handbook.docx',
        contentType: 'application/pdf',
        sizeBytes: 2048,
        owningDepartment: 'finance',
        uploadedBy: 'user_admin',
        uploadedAt: '2026-10-15T09:00:00Z',
        status: 'approved',
        reviewedBy: 'user_admin',
        reviewedAt: '2026-10-16T10:30:00Z',
      },
      {
        id: '6eaf0a18-7d4d-42ed-8228-3fad93da169d',
        filename: 'Q3 Budget.pdf',
        contentType: 'application/pdf',
        sizeBytes: 2048,
        owningDepartment: 'finance',
        uploadedBy: 'user_manager',
        uploadedAt: '2026-10-15T09:00:00Z',
        status: 'pending_approval',
        reviewedBy: null,
        reviewedAt: null,
      },
    ])
  })

  it('returns an empty list when the user may see no documents', async () => {
    respondWith(200, [])

    expect(await listDocuments(token)).toEqual([])
  })

  it('accepts every status the backend has', async () => {
    respondWith(200, ['pending_approval', 'approved', 'rejected'].map((status) => ({ ...pending, status })))

    const statuses = (await listDocuments(token)).map((d) => d.status)

    expect(statuses).toEqual(['pending_approval', 'approved', 'rejected'])
  })

  it('calls GET /api/documents through apiGet with a fresh Clerk token', async () => {
    const fetchMock = respondWith(200, [])
    const getToken = vi.fn(token)

    await listDocuments(getToken)

    expect(getToken).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/documents')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer session-token')
    expect(init.cache).toBe('no-store')
  })

  // The security-relevant ones.

  it('leaves out anything the frontend type does not define', async () => {
    respondWith(200, [{ ...pending, storage_key: 'abc123', sha256: 'f'.repeat(64) }])

    const [document] = await listDocuments(token)

    expect(document).not.toHaveProperty('storage_key')
    expect(document).not.toHaveProperty('sha256')
    expect(Object.keys(document)).toHaveLength(10)
  })

  it.each([
    ['a status the backend does not have', { ...pending, status: 'processing' }],
    ['a missing field', Object.fromEntries(Object.entries(pending).filter(([key]) => key !== 'owning_department'))],
    ['an id that is not a UUID', { ...pending, id: '42' }],
    ['a size that is not a whole number', { ...pending, size_bytes: '2048' }],
    ['a negative size', { ...pending, size_bytes: -1 }],
    ['an empty filename', { ...pending, filename: '' }],
    ['an invalid upload time', { ...pending, uploaded_at: 'yesterday' }],
    ['a reviewer that is not text or null', { ...pending, reviewed_by: 42 }],
    ['an item that is not an object', 'Q3 Budget.pdf'],
  ])('rejects a response with %s', async (_case, item) => {
    respondWith(200, [item])

    const error = await failure(listDocuments(token))

    expect(error.kind).toBe('invalid-response')
    // the error never repeats what the backend sent
    expect(error.message).not.toContain('Q3 Budget')
    expect(error.message).not.toContain('user_manager')
  })

  it('rejects a body that is not a list', async () => {
    respondWith(200, { documents: [pending] })

    const error = await failure(listDocuments(token))

    expect(error.kind).toBe('invalid-response')
  })

  it.each([401, 403, 500])('passes on the %i error with its status', async (status) => {
    respondWith(status, { detail: 'Access denied' })

    const error = await failure(listDocuments(token))

    expect(error.kind).toBe('http')
    expect(error.status).toBe(status)
  })

  it('sends nothing when Clerk has no token', async () => {
    const fetchMock = respondWith(200, [])

    const error = await failure(listDocuments(async () => null))

    expect(error.kind).toBe('no-token')
    expect(fetchMock).not.toHaveBeenCalled()
  })
})

describe('uploadDocument', () => {
  const file = new File(['%PDF-1.7 synthetic'], 'Q3 Budget.pdf', { type: 'application/pdf' })

  it('sends the file, department and explicit rules as the backend expects', async () => {
    const fetchMock = respondWith(201, pending)

    await uploadDocument(token, {
      file,
      owningDepartment: 'finance',
      accessRules: [
        { effect: 'allow', subjectType: 'department', subjectValue: 'finance' },
        { effect: 'deny', subjectType: 'role', subjectValue: 'employee' },
      ],
    })

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/documents')
    expect(init.method).toBe('POST')
    const body = init.body as FormData
    expect(body.get('file')).toBe(file)
    expect(body.get('owning_department')).toBe('finance')
    expect(JSON.parse(body.get('access_rules') as string)).toEqual([
      { effect: 'allow', subject_type: 'department', subject_value: 'finance' },
      { effect: 'deny', subject_type: 'role', subject_value: 'employee' },
    ])
  })

  // no rule is ever added by default (docs/decisions/0013)
  it('sends an empty rule list when the uploader chose none', async () => {
    const fetchMock = respondWith(201, pending)

    await uploadDocument(token, { file, owningDepartment: 'finance', accessRules: [] })

    const body = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].body as FormData
    expect(body.get('access_rules')).toBe('[]')
  })

  it('returns the stored document in frontend naming', async () => {
    respondWith(201, pending)

    const document = await uploadDocument(token, { file, owningDepartment: 'finance', accessRules: [] })

    expect(document).toMatchObject({ filename: 'Q3 Budget.pdf', status: 'pending_approval', owningDepartment: 'finance' })
    expect(document).not.toHaveProperty('storage_key')
  })

  it('rejects a malformed success response', async () => {
    respondWith(201, { ...pending, status: 'indexed' })

    const error = await failure(uploadDocument(token, { file, owningDepartment: 'finance', accessRules: [] }))

    expect(error.kind).toBe('invalid-response')
  })

  it('passes on a refusal with the backend detail', async () => {
    respondWith(422, { detail: 'File was blocked by malware scanning' })

    const error = await failure(uploadDocument(token, { file, owningDepartment: 'finance', accessRules: [] }))

    expect(error.status).toBe(422)
    expect(error.detail).toBe('File was blocked by malware scanning')
  })
})

describe('reviewDocument', () => {
  const decided = (status: string) => ({
    ...pending, status, reviewed_by: 'user_admin', reviewed_at: '2026-10-16T10:30:00Z',
  })

  it.each([
    ['approve', 'approved'],
    ['reject', 'rejected'],
  ] as const)('%ss with a POST and no body, and returns the decided document', async (decision, status) => {
    const fetchMock = respondWith(200, decided(status))

    const document = await reviewDocument(token, pending.id, decision)

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe(`/api/documents/${pending.id}/${decision}`)
    expect(init.method).toBe('POST')
    expect(init.body).toBeUndefined()
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer session-token')
    expect(document).toMatchObject({ id: pending.id, status, reviewedAt: '2026-10-16T10:30:00Z' })
  })

  // the path is built only from a real id, never from arbitrary text
  it('sends nothing for an id that is not a UUID', async () => {
    const fetchMock = respondWith(200, decided('approved'))

    await expect(reviewDocument(token, '../users', 'approve')).rejects.toThrow()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it.each([
    ['another document', { ...decided('approved'), id: approved.id }],
    ['the wrong status', decided('pending_approval')],
    ['an unknown status', decided('indexed')],
  ])('rejects an answer about %s', async (_case, body) => {
    respondWith(200, body)

    const error = await failure(reviewDocument(token, pending.id, 'approve'))

    expect(error.kind).toBe('invalid-response')
  })

  it('passes on the status and never reads the error body', async () => {
    respondWith(409, { detail: 'Document is not pending approval' })

    const error = await failure(reviewDocument(token, pending.id, 'reject'))

    expect(error.status).toBe(409)
    expect(error.detail).toBeNull()
  })
})
