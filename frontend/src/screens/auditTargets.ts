import type { AuditEvent } from '../api/audit'

/**
 * What the audit log shows for an event's actor and target. Names come only
 * from the lists the Super Admin can already read (users, documents, deleted
 * documents); nothing is invented, and an id that cannot be named gets a
 * plain description, never a guessed name. The stored ids stay in the event
 * and are shown in its details.
 *
 * Each list is undefined while it loads and null when it could not be read,
 * so "the name is unavailable" is never confused with "the item no longer
 * exists".
 */
type Lookup<T> = Map<string, T> | null | undefined

export type AuditLookups = {
  users: Lookup<string | null>
  documents: Lookup<string>
  deletedDocuments: Lookup<string>
}

const LOADING = '…'

// actions whose target is a document id (docs/decisions/0020, 0022)
const DOCUMENT_ACTIONS = new Set([
  'document.upload',
  'document.approve',
  'document.reject',
  'document.download',
  'document.delete',
  'document.restore',
  'document.request_deletion',
  'document.request_purge',
  'document.purge',
  'knowledge.reindex',
])

// a successful decision records the document; a refused one records the
// deletion request it was about
const DELETION_REQUEST_ACTIONS = new Set([
  'document.approve_deletion_request',
  'document.reject_deletion_request',
  'document.cancel_deletion_request',
])

const CONVERSATION_ACTIONS = new Set(['ai.conversation_read', 'ai.conversation_delete'])

// the old id of a corrected account no longer belongs to anyone
const RETIRED_USER_ID_ACTIONS = new Set(['user.id_correction_from'])

export function describeActor(actorId: string, lookups: AuditLookups): string {
  if (actorId.startsWith('system:')) return 'System'
  if (lookups.users === undefined) return LOADING
  if (lookups.users === null) return 'Name unavailable'
  // an account no longer listed, or a caller who never had one
  if (!lookups.users.has(actorId)) return 'Unknown user'
  return lookups.users.get(actorId) ?? 'Name not set'
}

function describeDocument(id: string, lookups: AuditLookups): string {
  const active = lookups.documents?.get(id)
  if (active) return active
  const deleted = lookups.deletedDocuments?.get(id)
  if (deleted) return `${deleted} (deleted)`
  if (lookups.documents === undefined || lookups.deletedDocuments === undefined) return LOADING
  if (lookups.documents === null || lookups.deletedDocuments === null) return 'A document (name unavailable)'
  // permanently deleted, or never stored: its name is no longer known
  return 'Document no longer available'
}

export function describeTarget(event: AuditEvent, lookups: AuditLookups): string {
  const id = event.targetId
  if (id === null) return '—'
  if (DOCUMENT_ACTIONS.has(event.action)) return describeDocument(id, lookups)
  if (DELETION_REQUEST_ACTIONS.has(event.action)) {
    return event.outcome === 'success' ? describeDocument(id, lookups) : 'A deletion request'
  }
  if (RETIRED_USER_ID_ACTIONS.has(event.action)) return 'A former account id'
  if (event.action.startsWith('user.')) {
    if (lookups.users === undefined) return LOADING
    if (lookups.users === null) return 'A user (name unavailable)'
    const name = lookups.users.get(id)
    return name ?? (lookups.users.has(id) ? 'A user without a name' : 'A user no longer listed')
  }
  // conversations are private to their owner, so nobody else gets a title
  if (CONVERSATION_ACTIONS.has(event.action)) return 'A conversation'
  return 'Not shown here'
}
