import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { listAuditEvents } from './audit'

const token = async () => 'session-token'

// one event exactly as the backend's AuditEventResponse serializes it
const stored = {
  id: '3f2b8c1e-5d4a-4b6c-8e7f-9a0b1c2d3e4f',
  occurred_at: '2026-10-22T09:02:00Z',
  actor_id: 'user_2abcDEF',
  action: 'document.approve',
  outcome: 'success',
  target_id: '6eaf0a18-7d4d-42ed-8228-3fad93da169d',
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

function url(fetchMock: ReturnType<typeof respondWith>) {
  return (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[0]
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('listAuditEvents', () => {
  it('reads GET /audit/events with the Clerk token and keeps only stored fields', async () => {
    const fetchMock = respondWith(200, [{ ...stored, actor_name: 'invented', detail: 'x' }])

    const events = await listAuditEvents(token)

    expect(url(fetchMock)).toBe('/api/audit/events')
    const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1]
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer session-token')
    expect(events).toEqual([{
      id: stored.id,
      occurredAt: '2026-10-22T09:02:00Z',
      actorId: 'user_2abcDEF',
      action: 'document.approve',
      outcome: 'success',
      targetId: stored.target_id,
    }])
  })

  it('sends the action and outcome filters as query parameters', async () => {
    const fetchMock = respondWith(200, [])

    await listAuditEvents(token, { action: 'document.reject', outcome: 'denied' })

    expect(url(fetchMock)).toBe('/api/audit/events?action=document.reject&outcome=denied')
  })

  it('accepts an event without a target', async () => {
    respondWith(200, [{ ...stored, target_id: null }])

    const [event] = await listAuditEvents(token)

    expect(event.targetId).toBeNull()
  })

  it.each([
    ['a body that is not a list', { events: [] }],
    ['more than 200 events', Array(201).fill(stored)],
    ['an outcome the backend does not have', [{ ...stored, outcome: 'failed' }]],
    ['an unparseable time', [{ ...stored, occurred_at: 'yesterday' }]],
    ['a malformed id', [{ ...stored, id: 'a1' }]],
    ['a missing actor', [{ ...stored, actor_id: '' }]],
    ['an action that is not a stored name', [{ ...stored, action: '<script>' }]],
    ['a target that is not text', [{ ...stored, target_id: 5 }]],
  ])('rejects %s', async (_case, body) => {
    respondWith(200, body)

    await expect(listAuditEvents(token)).rejects.toMatchObject({ kind: 'invalid-response' })
  })

  it('passes on a refusal without reading its body', async () => {
    respondWith(403, { detail: 'Audit access not allowed' })

    await expect(listAuditEvents(token)).rejects.toMatchObject({ status: 403, detail: null })
  })
})
