import { ApiError, apiGet } from './http'

export type AuditOutcome = 'success' | 'denied' | 'failed'

/**
 * One audit event as GET /audit/events returns it (docs/decisions/0019):
 * exactly what the backend stores. There is no actor name, email, role at
 * the time or free-text detail, because none is recorded.
 */
export type AuditEvent = {
  id: string
  occurredAt: string
  /** The Clerk user id of whoever acted. */
  actorId: string
  /** A dotted action name such as document.approve. */
  action: string
  outcome: AuditOutcome
  /** What the action was about (a document or user id), when it had one. */
  targetId: string | null
  /**
   * The actor's department when the event was recorded (docs/decisions/0035).
   * Null when it was not recorded: every event from before departments were
   * recorded, and actors without an account. Never inferred.
   */
  department: string | null
}

/**
 * Every filter is applied by the backend in its database query. `from` is
 * included and `to` is not; both are ISO times with a timezone.
 */
export type AuditFilter = {
  action?: string
  outcome?: AuditOutcome
  actor?: string
  department?: string
  from?: string
  to?: string
}

/** The backend returns at most this many events, newest first. */
export const MAX_AUDIT_EVENTS = 200

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const ACTION = /^[a-z_]+(\.[a-z_]+)*$/
const OUTCOMES: readonly string[] = ['success', 'denied', 'failed']

/**
 * The newest audit events, optionally filtered. Super Admin only: anyone
 * else gets 403 from the backend, and the attempt is audited.
 */
export async function listAuditEvents(
  getToken: () => Promise<string | null>,
  filter: AuditFilter = {}
): Promise<AuditEvent[]> {
  const params = new URLSearchParams()
  if (filter.action) params.set('action', filter.action)
  if (filter.outcome) params.set('outcome', filter.outcome)
  if (filter.actor) params.set('actor', filter.actor)
  if (filter.department) params.set('department', filter.department)
  if (filter.from) params.set('from', filter.from)
  if (filter.to) params.set('to', filter.to)
  const query = params.toString()
  const body = await apiGet(`/audit/events${query ? `?${query}` : ''}`, getToken)
  if (!Array.isArray(body) || body.length > MAX_AUDIT_EVENTS) throw malformed()
  return body.map(toAuditEvent)
}

// every field is checked and only the stored ones are kept
function toAuditEvent(item: unknown): AuditEvent {
  if (typeof item !== 'object' || item === null || Array.isArray(item)) throw malformed()
  const raw = item as Record<string, unknown>
  const {
    id, occurred_at: occurredAt, actor_id: actorId, action, outcome, target_id: targetId, department,
  } = raw

  if (typeof id !== 'string' || !UUID.test(id)) throw malformed()
  if (typeof occurredAt !== 'string' || Number.isNaN(Date.parse(occurredAt))) throw malformed()
  if (typeof actorId !== 'string' || actorId === '') throw malformed()
  if (typeof action !== 'string' || !ACTION.test(action)) throw malformed()
  if (typeof outcome !== 'string' || !OUTCOMES.includes(outcome)) throw malformed()
  if (targetId !== null && (typeof targetId !== 'string' || targetId === '')) throw malformed()
  if (department !== null && (typeof department !== 'string' || department === '')) throw malformed()

  return { id, occurredAt, actorId, action, outcome: outcome as AuditOutcome, targetId, department }
}

function malformed(): ApiError {
  return new ApiError('invalid-response', null, 'Unexpected response from the server.')
}
