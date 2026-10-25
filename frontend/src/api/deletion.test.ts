import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import {
  deleteDocument,
  downloadDocument,
  listDeletedDocuments,
  purgeDocument,
  requestDeletion,
} from './deletion'

const token = async () => 'session-token'
const ID = '6eaf0a18-7d4d-42ed-8228-3fad93da169d'
const DOC = {
  id: ID, filename: 'Q3.pdf', content_type: 'application/pdf', size_bytes: 10,
  owning_department: 'finance', uploaded_by: 'user_m', uploaded_at: '2026-10-15T09:00:00Z',
  status: 'approved', reviewed_by: null, reviewed_at: null,
}
const DELETED = {
  ...DOC, deleted_at: '2026-10-20T09:00:00Z', deletion_source: 'direct',
  purge_after: '2026-11-19T09:00:00Z', purge_state: 'failed', purge_requested_at: null,
  purge_attempts: 2, last_purge_attempt_at: '2026-10-21T15:00:00Z',
  last_purge_error: 'storage_unavailable', next_purge_run_at: '2026-10-22T15:00:00Z',
}

function respondWith(status: number, body: unknown, blob?: Blob) {
  const fetchMock = vi.fn(async () => ({
    status,
    ok: status >= 200 && status < 300,
    headers: new Headers({ 'Content-Type': 'application/json' }),
    json: async () => body,
    blob: async () => blob ?? new Blob(),
  }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function sent(fetchMock: ReturnType<typeof respondWith>) {
  return fetchMock.mock.calls[0] as unknown as [string, RequestInit]
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('deletion client', () => {
  it('downloads with the token in a header, never in the URL', async () => {
    const fetchMock = respondWith(200, null, new Blob(['%PDF']))

    const blob = await downloadDocument(token, ID)

    const [url, init] = sent(fetchMock)
    expect(url).toBe(`/api/documents/${ID}/content`)
    expect(url).not.toContain('token')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer session-token')
    expect(await blob.text()).toBe('%PDF')
  })

  it('soft-deletes with DELETE and a reason', async () => {
    const fetchMock = respondWith(200, DOC)

    await deleteDocument(token, ID, 'Outdated')

    const [url, init] = sent(fetchMock)
    expect([url, init.method]).toEqual([`/api/documents/${ID}`, 'DELETE'])
    expect(JSON.parse(init.body as string)).toEqual({ reason: 'Outdated' })
  })

  it.each([
    [200, { document_id: ID, status: 'purged' }, 'purged'],
    [202, { document_id: ID, status: 'failed' }, 'failed'],
  ])('reports a purge as the backend answered (%i)', async (status, body, expected) => {
    respondWith(status, body)

    expect(await purgeDocument(token, ID, 'Legal')).toBe(expected)
  })

  it('reads the purge state and a safe error code of deleted documents', async () => {
    respondWith(200, [DELETED])

    const [doc] = await listDeletedDocuments(token)

    expect(doc).toMatchObject({
      purgeState: 'failed', purgeAttempts: 2, lastPurgeError: 'storage_unavailable',
      nextPurgeRunAt: '2026-10-22T15:00:00Z',
    })
  })

  it('rejects an unknown purge state', async () => {
    respondWith(200, [{ ...DELETED, purge_state: 'done' }])

    await expect(listDeletedDocuments(token)).rejects.toMatchObject({ kind: 'invalid-response' })
  })

  it('never puts a crafted id into the path', async () => {
    const fetchMock = respondWith(200, {})

    await expect(requestDeletion(token, '../users', 'x')).rejects.toBeTruthy()
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
