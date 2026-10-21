import { ApiError, apiGet } from './http'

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

// apiGet returns `unknown`: every field is checked before it is used, and
// only the known fields are copied, so anything unexpected is left behind
function toDocumentSummary(item: unknown): DocumentSummary {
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
  }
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
