import { ApiError, apiGet, apiPost, apiPostForm } from './http'

/** The document stages the backend has today (docs/decisions/0010). */
export type DocumentStatus = 'pending_approval' | 'approved' | 'rejected'

/**
 * One document as GET /documents returns it, in frontend naming. Mirrors
 * DocumentResponse on the backend: storage keys, hashes and access rules are
 * never part of it.
 *
 * `uploadedBy` and `reviewedBy` are Clerk user ids, not names; showing a name
 * needs a separate lookup. Times are ISO 8601 strings in UTC.
 */
export type DocumentSummary = {
  id: string
  filename: string
  contentType: string
  sizeBytes: number
  owningDepartment: string
  uploadedBy: string
  uploadedAt: string
  status: DocumentStatus
  reviewedBy: string | null
  reviewedAt: string | null
  /** A pending Manager deletion request; present only for Super Admins and
   *  the Manager who asked (docs/decisions/0020). */
  deletionRequest?: PendingDeletionRequest
}

export type PendingDeletionRequest = {
  id: string
  requestedAt: string
  mine: boolean
}

const STATUSES: readonly string[] = ['pending_approval', 'approved', 'rejected']
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

/**
 * The documents the signed-in user may see, newest first. The backend decides
 * visibility from the token; nothing here filters or adds documents.
 */
export async function listDocuments(
  getToken: () => Promise<string | null>
): Promise<DocumentSummary[]> {
  const body = await apiGet('/documents', getToken)
  if (!Array.isArray(body)) throw malformed()
  return body.map(toDocumentSummary)
}

/** One explicit access rule, as the backend's access policy defines it
 *  (docs/decisions/0009). The backend checks scope and validity. */
export type AccessRule = {
  effect: 'allow' | 'deny'
  subjectType: 'role' | 'department' | 'user'
  subjectValue: string
}

export type UploadRequest = {
  file: File
  owningDepartment: string
  /** Explicit rules only; [] is valid and grants nobody else access. */
  accessRules: AccessRule[]
}

/**
 * Uploads a document as the signed-in user (POST /documents, decision 0013)
 * and returns it as the backend stored it. The backend decides whether the
 * caller may upload, scans the file and sets its status.
 */
export async function uploadDocument(
  getToken: () => Promise<string | null>,
  request: UploadRequest
): Promise<DocumentSummary> {
  const form = new FormData()
  form.append('file', request.file)
  form.append('owning_department', request.owningDepartment)
  form.append(
    'access_rules',
    JSON.stringify(
      request.accessRules.map((rule) => ({
        effect: rule.effect,
        subject_type: rule.subjectType,
        subject_value: rule.subjectValue,
      }))
    )
  )
  return toDocumentSummary(await apiPostForm('/documents', form, getToken))
}

export type ReviewDecision = 'approve' | 'reject'

const DECIDED_STATUS: Record<ReviewDecision, DocumentStatus> = {
  approve: 'approved',
  reject: 'rejected',
}

/**
 * Approves or rejects a pending document (Super Admin only; POST
 * /documents/{id}/approve or /reject, docs/decisions/0017) and returns it as
 * the backend stored it. Approval keeps the uploader's proposed access rules.
 * The backend checks the role, the document and its status; a document that
 * is no longer pending answers 409.
 */
export async function reviewDocument(
  getToken: () => Promise<string | null>,
  documentId: string,
  decision: ReviewDecision
): Promise<DocumentSummary> {
  // only a real id goes into the path, so it can never point elsewhere
  if (!UUID.test(documentId)) throw new Error('Not a document id')
  const document = toDocumentSummary(
    await apiPost(`/documents/${documentId}/${decision}`, getToken)
  )
  // the answer must be the document asked about, in the decided status
  if (document.id !== documentId || document.status !== DECIDED_STATUS[decision]) {
    throw malformed()
  }
  return document
}

// apiGet returns `unknown`: every field is checked before it is used, and
// only the known fields are copied, so anything unexpected is left behind
export function toDocumentSummary(item: unknown): DocumentSummary {
  if (typeof item !== 'object' || item === null || Array.isArray(item)) throw malformed()
  const raw = item as Record<string, unknown>

  const id = text(raw.id)
  if (!UUID.test(id)) throw malformed()
  const status = text(raw.status)
  if (!STATUSES.includes(status)) throw malformed()
  const sizeBytes = raw.size_bytes
  if (typeof sizeBytes !== 'number' || !Number.isSafeInteger(sizeBytes) || sizeBytes < 0) {
    throw malformed()
  }

  return {
    id,
    filename: text(raw.filename),
    contentType: text(raw.content_type),
    sizeBytes,
    owningDepartment: text(raw.owning_department),
    uploadedBy: text(raw.uploaded_by),
    uploadedAt: timestamp(raw.uploaded_at),
    status: status as DocumentStatus,
    reviewedBy: raw.reviewed_by === null ? null : text(raw.reviewed_by),
    reviewedAt: raw.reviewed_at === null ? null : timestamp(raw.reviewed_at),
    ...pendingRequest(raw.deletion_request),
  }
}

function pendingRequest(value: unknown): { deletionRequest?: PendingDeletionRequest } {
  if (value === undefined || value === null) return {}
  if (typeof value !== 'object' || Array.isArray(value)) throw malformed()
  const raw = value as Record<string, unknown>
  const id = text(raw.id)
  if (!UUID.test(id) || typeof raw.mine !== 'boolean') throw malformed()
  return { deletionRequest: { id, requestedAt: timestamp(raw.requested_at), mine: raw.mine } }
}

export function documentText(value: unknown): string {
  return text(value)
}

export function documentTimestamp(value: unknown): string {
  return timestamp(value)
}

export function isDocumentId(value: string): boolean {
  return UUID.test(value)
}

function text(value: unknown): string {
  if (typeof value !== 'string' || value === '') throw malformed()
  return value
}

function timestamp(value: unknown): string {
  const iso = text(value)
  if (Number.isNaN(Date.parse(iso))) throw malformed()
  return iso
}

// the same safe error as any other unexpected response; it never repeats the
// body, which may hold document names or user ids
function malformed(): ApiError {
  return new ApiError('invalid-response', null, 'Unexpected response from the server.')
}
