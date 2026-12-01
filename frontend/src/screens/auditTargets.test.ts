import { describe, it, expect } from 'vitest'
import type { AuditEvent } from '../api/audit'
import { describeActor, describeTarget, type AuditLookups } from './auditTargets'

// names come only from the lists the Super Admin can read; anything that
// cannot be named gets a plain description, never an id or a guess
const DOC = '6eaf0a18-7d4d-42ed-8228-3fad93da169d'
const GONE = '7b1c2d3e-4f5a-4b6c-8d7e-9f0a1b2c3d4e'
const DELETED = '1c2d3e4f-5a6b-4c7d-8e9f-0a1b2c3d4e5f'

const LOADED: AuditLookups = {
  users: new Map([['user_alex', 'Alex Reyes'], ['user_unnamed', null]]),
  documents: new Map([[DOC, 'Q3 Budget.pdf']]),
  deletedDocuments: new Map([[DELETED, 'Old Policy.pdf']]),
}
const LOADING: AuditLookups = { users: undefined, documents: undefined, deletedDocuments: undefined }
const FAILED: AuditLookups = { users: null, documents: null, deletedDocuments: null }

function event(action: string, targetId: string | null, outcome: AuditEvent['outcome'] = 'success'): AuditEvent {
  return {
    id: '3f2b8c1e-5d4a-4b6c-8e7f-9a0b1c2d3e4f', occurredAt: '2026-11-30T09:00:00Z', actorId: 'user_alex',
    action, outcome, targetId, department: null,
  }
}

describe('describeActor', () => {
  it.each([
    ['a listed user', 'user_alex', LOADED, 'Alex Reyes'],
    ['a listed user without a name', 'user_unnamed', LOADED, 'Name not set'],
    ['someone not listed', 'user_unknown', LOADED, 'Unknown user'],
    ['a system job', 'system:retention', LOADED, 'System'],
    ['anyone while the list loads', 'user_alex', LOADING, '…'],
    ['anyone when the list cannot be read', 'user_alex', FAILED, 'Name unavailable'],
  ])('names %s', (_case, actorId, lookups, expected) => {
    expect(describeActor(actorId, lookups)).toBe(expected)
  })
})

describe('describeTarget', () => {
  it.each([
    ['no target', event('ai.ask', null), LOADED, '—'],
    ['an active document', event('document.download', DOC), LOADED, 'Q3 Budget.pdf'],
    ['a deleted document', event('document.restore', DELETED), LOADED, 'Old Policy.pdf (deleted)'],
    ['a purged document', event('document.purge', GONE), LOADED, 'Document no longer available'],
    ['a reindexed document', event('knowledge.reindex', DOC), LOADED, 'Q3 Budget.pdf'],
    ['a document while lists load', event('document.download', DOC), LOADING, '…'],
    ['a document when lists cannot be read', event('document.download', DOC), FAILED, 'A document (name unavailable)'],
    ['an approved deletion request (its document)', event('document.approve_deletion_request', DOC), LOADED, 'Q3 Budget.pdf'],
    ['a refused deletion request (the request)', event('document.reject_deletion_request', DOC, 'denied'), LOADED, 'A deletion request'],
    ['a user', event('user.access_change', 'user_alex'), LOADED, 'Alex Reyes'],
    ['a user without a name', event('user.enable', 'user_unnamed'), LOADED, 'A user without a name'],
    ['a user no longer listed', event('user.disable', 'user_gone'), LOADED, 'A user no longer listed'],
    ['a user when the list cannot be read', event('user.provision', 'user_alex'), FAILED, 'A user (name unavailable)'],
    ['the old id of a corrected account', event('user.id_correction_from', 'user_old'), LOADED, 'A former account id'],
    ['a conversation', event('ai.conversation_read', DOC), LOADED, 'A conversation'],
    ['an unknown kind of target', event('document.archive', DOC), LOADED, 'Not shown here'],
  ])('describes %s', (_case, audited, lookups, expected) => {
    expect(describeTarget(audited, lookups)).toBe(expected)
  })
})
