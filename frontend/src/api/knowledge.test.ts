import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { knowledgeStatus, reindexDocument } from './knowledge'

const token = async () => 'session-token'
const ID = '6eaf0a18-7d4d-42ed-8228-3fad93da169d'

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

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('knowledgeStatus', () => {
  it('reads each document state and whether a provider is configured', async () => {
    respondWith(200, {
      provider_configured: false,
      documents: [{ document_id: ID, state: 'not_indexable', problem: 'no_text' }],
    })

    const status = await knowledgeStatus(token)

    expect(status.providerConfigured).toBe(false)
    expect(status.documents.get(ID)).toEqual({ state: 'not_indexable', problem: 'no_text' })
  })

  it.each([
    ['an unknown state', { provider_configured: true, documents: [{ document_id: ID, state: 'done', problem: null }] }],
    ['an unknown problem', { provider_configured: true, documents: [{ document_id: ID, state: 'failed', problem: 'stack trace' }] }],
    ['a document id that is not one', { provider_configured: true, documents: [{ document_id: 'x', state: 'queued', problem: null }] }],
    ['a missing provider flag', { documents: [] }],
  ])('rejects %s', async (_case, body) => {
    respondWith(200, body)

    await expect(knowledgeStatus(token)).rejects.toMatchObject({ kind: 'invalid-response' })
  })
})

describe('reindexDocument', () => {
  it('POSTs to the reindex endpoint of that document', async () => {
    const fetchMock = respondWith(200, { document_id: ID, state: 'queued', problem: null })

    const index = await reindexDocument(token, ID)

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe(`/api/knowledge/documents/${ID}/reindex`)
    expect(init.method).toBe('POST')
    expect(index).toEqual({ state: 'queued', problem: null })
  })

  it('never puts a crafted id into the path', async () => {
    const fetchMock = respondWith(200, {})

    await expect(reindexDocument(token, '../audit/events')).rejects.toBeTruthy()
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
