import { ApiError, apiDeleteJson, apiGet, apiGetBlob, apiPost, apiPostJson } from './http'
import {
  documentText,
  documentTimestamp,
  isDocumentId,
  toDocumentSummary,
  type DocumentSummary,
} from './documents'

/**
 * Downloading, deletion requests, soft deletion, restore and permanent
 * deletion (docs/decisions/0020). The backend authorizes every call from the
 * session token; nothing here decides who may do what.
 */

export type PurgeState = 'scheduled' | 'in_progress' | 'failed'

export type DeletedDocument = DocumentSummary & {
  deletedAt: string
  deletionSource: 'direct' | 'request'
  purgeAfter: string
  purgeState: PurgeState
  purgeRequestedAt: string | null
  purgeAttempts: number
  lastPurgeAttemptAt: string | null
  /** A fixed code such as storage_unavailable, never internal details. */
  lastPurgeError: string | null
  nextPurgeRunAt: string
}

export type DeletionRequestStatus = 'pending' | 'cancelled' | 'rejected' | 'approved'

export type DeletionRequestItem = {
  id: string
  documentId: string
  status: DeletionRequestStatus
  requestedAt: string
  decidedAt: string | null
  /** Super Admin only. */
  reason: string | null
  requestedBy: string | null
  /** Null once the caller may no longer see the document. */
  filename: string | null
}

type GetToken = () => Promise<string | null>

const PURGE_STATES: readonly string[] = ['scheduled', 'in_progress', 'failed']
const REQUEST_STATUSES: readonly string[] = ['pending', 'cancelled', 'rejected', 'approved']

function documentPath(documentId: string, suffix = ''): string {
  if (!isDocumentId(documentId)) throw malformed()
  return `/documents/${documentId}${suffix}`
}

function requestPath(requestId: string, action: string): string {
  if (!isDocumentId(requestId)) throw malformed()
  return `/documents/deletion-requests/${requestId}/${action}`
}

/** The original file, sent with the token in a header (never in a URL). */
export function downloadDocument(getToken: GetToken, documentId: string): Promise<Blob> {
  return apiGetBlob(documentPath(documentId, '/content'), getToken)
}

export async function deleteDocument(
  getToken: GetToken, documentId: string, reason: string
): Promise<DocumentSummary> {
  return toDocumentSummary(await apiDeleteJson(documentPath(documentId), { reason }, getToken))
}

export async function restoreDocument(getToken: GetToken, documentId: string): Promise<DocumentSummary> {
  return toDocumentSummary(await apiPost(documentPath(documentId, '/restore'), getToken))
}

export async function listDeletedDocuments(getToken: GetToken): Promise<DeletedDocument[]> {
  const body = await apiGet('/documents/deleted', getToken)
  if (!Array.isArray(body)) throw malformed()
  return body.map(toDeletedDocument)
}

/** 'purged' only after the backend verified the deletion; 'failed' means it
 *  will be retried at the next daily run. */
export async function purgeDocument(
  getToken: GetToken, documentId: string, reason: string
): Promise<'purged' | 'failed'> {
  const body = await apiPostJson(documentPath(documentId, '/purge'), { reason }, getToken)
  const status = (body as { status?: unknown } | null)?.status
  if (status !== 'purged' && status !== 'failed') throw malformed()
  return status
}

export async function requestDeletion(
  getToken: GetToken, documentId: string, reason: string
): Promise<DeletionRequestItem> {
  return toRequest(await apiPostJson(documentPath(documentId, '/deletion-requests'), { reason }, getToken))
}

export async function listDeletionRequests(getToken: GetToken): Promise<DeletionRequestItem[]> {
  const body = await apiGet('/documents/deletion-requests', getToken)
  if (!Array.isArray(body)) throw malformed()
  return body.map(toRequest)
}

export async function cancelDeletionRequest(getToken: GetToken, requestId: string): Promise<DeletionRequestItem> {
  return toRequest(await apiPostJson(requestPath(requestId, 'cancel'), {}, getToken))
}

export async function rejectDeletionRequest(getToken: GetToken, requestId: string): Promise<DeletionRequestItem> {
  return toRequest(await apiPostJson(requestPath(requestId, 'reject'), {}, getToken))
}

export async function approveDeletionRequest(getToken: GetToken, requestId: string): Promise<DocumentSummary> {
  return toDocumentSummary(await apiPostJson(requestPath(requestId, 'approve'), {}, getToken))
}

function toDeletedDocument(item: unknown): DeletedDocument {
  const summary = toDocumentSummary(item)
  const raw = item as Record<string, unknown>
  const state = documentText(raw.purge_state)
  const source = documentText(raw.deletion_source)
  if (!PURGE_STATES.includes(state) || (source !== 'direct' && source !== 'request')) throw malformed()
  const attempts = raw.purge_attempts
  if (typeof attempts !== 'number' || !Number.isSafeInteger(attempts) || attempts < 0) throw malformed()
  const optionalTime = (v: unknown) => (v === null ? null : documentTimestamp(v))
  const error = raw.last_purge_error
  if (error !== null && typeof error !== 'string') throw malformed()
  return {
    ...summary,
    deletedAt: documentTimestamp(raw.deleted_at),
    deletionSource: source,
    purgeAfter: documentTimestamp(raw.purge_after),
    purgeState: state as PurgeState,
    purgeRequestedAt: optionalTime(raw.purge_requested_at),
    purgeAttempts: attempts,
    lastPurgeAttemptAt: optionalTime(raw.last_purge_attempt_at),
    lastPurgeError: error,
    nextPurgeRunAt: documentTimestamp(raw.next_purge_run_at),
  }
}

function toRequest(item: unknown): DeletionRequestItem {
  if (typeof item !== 'object' || item === null || Array.isArray(item)) throw malformed()
  const raw = item as Record<string, unknown>
  const id = documentText(raw.id)
  const documentId = documentText(raw.document_id)
  const status = documentText(raw.status)
  if (!isDocumentId(id) || !isDocumentId(documentId) || !REQUEST_STATUSES.includes(status)) throw malformed()
  const optionalText = (v: unknown) => {
    if (v === null || v === undefined) return null
    if (typeof v !== 'string') throw malformed()
    return v
  }
  return {
    id,
    documentId,
    status: status as DeletionRequestStatus,
    requestedAt: documentTimestamp(raw.requested_at),
    decidedAt: raw.decided_at === null || raw.decided_at === undefined ? null : documentTimestamp(raw.decided_at),
    reason: optionalText(raw.reason),
    requestedBy: optionalText(raw.requested_by),
    filename: optionalText(raw.filename),
  }
}

function malformed(): ApiError {
  return new ApiError('invalid-response', null, 'Unexpected response from the server.')
}
