import type { DocumentStatus } from '../api/documents'
import { ApiError } from '../api/http'
import type { DocumentIndex, IndexProblem } from '../api/knowledge'

/** Readable labels for the backend's statuses; the values stay as sent. */
export const STATUS_LABELS: Record<DocumentStatus, string> = {
  pending_approval: 'Pending approval',
  approved: 'Approved',
  rejected: 'Rejected',
}

/** Safe explanations of why a document is not available to the Copilot
 *  (specification §6: "Processing Failed: a safe explanation"). */
const PROBLEM_LABELS: Record<IndexProblem, string> = {
  extraction_failed: 'its text could not be read',
  no_text: 'it contains no readable text (for example a scanned PDF)',
  too_large: 'it is too large to index',
  embeddings_unavailable: 'the AI provider was unavailable',
  storage_unavailable: 'the file could not be read from storage',
}

/** Whether an approved document can be used by the Copilot, in plain words. */
export function describeIndex(index: DocumentIndex | undefined, providerConfigured: boolean): string {
  const state = index?.state ?? 'queued'
  const because = index?.problem ? `: ${PROBLEM_LABELS[index.problem]}` : ''
  switch (state) {
    case 'indexed':
      return 'Available to the Copilot'
    case 'indexing':
      return 'Being prepared for the Copilot'
    case 'failed':
      return `Not yet available to the Copilot${because}. It will be retried.`
    case 'not_indexable':
      return `Not available to the Copilot${because}`
    default:
      return providerConfigured
        ? 'Waiting to be prepared for the Copilot'
        : 'Waiting: the AI provider is not configured yet'
  }
}

export function formatDate(iso: string | null): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('en-AU', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

/**
 * What to tell the person when documents could not be loaded. A missing or
 * expired session asks them to sign in again; a 403 is final, so there is no
 * point offering a retry; anything else may be temporary.
 */
export type LoadProblem = {
  message: string
  action: 'sign-in' | 'retry' | null
}

/** File types the backend accepts (docs/decisions/0011). It checks the
 *  content too; this list only avoids pointless uploads. */
export const ACCEPTED_EXTENSIONS = ['.pdf', '.txt', '.csv', '.docx', '.xlsx', '.pptx'] as const

/** The backend's default limit, DOCUMENT_MAX_UPLOAD_BYTES (25 MiB). */
export const MAX_UPLOAD_BYTES = 25 * 1024 * 1024

/** A reason not to send the file at all, or null when it may be sent. */
export function checkFile(file: File | null): string | null {
  if (!file) return 'Choose a file to upload.'
  const name = file.name.toLowerCase()
  if (!ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return 'Choose a PDF, TXT, CSV, DOCX, XLSX or PPTX file.'
  }
  if (file.size === 0) return 'The file is empty.'
  if (file.size > MAX_UPLOAD_BYTES) return 'The file is larger than 25 MB.'
  return null
}

// the backend's department rule (docs/decisions/0034), step for step: only
// these ASCII whitespace characters are trimmed and only A-Z lowercased
const DEPARTMENT_EDGE_WHITESPACE = /^[ \t\n\r\v\f]+|[ \t\n\r\v\f]+$/g

/** A typed department in the canonical form the backend stores
 *  (docs/decisions/0016, 0034), so "Finance " and "finance" are one
 *  department. Anything the backend would refuse, such as a control
 *  character, is left as it is for the backend to refuse. */
export function normalizeDepartment(raw: string): string {
  return raw.replace(DEPARTMENT_EDGE_WHITESPACE, '').replace(/[A-Z]/g, (letter) => letter.toLowerCase())
}

/** Words written in capitals wherever they appear in a department id. The
 *  only place this is decided; add an acronym here, never at a call site. */
const DEPARTMENT_ACRONYMS: Record<string, string> = { it: 'IT', hr: 'HR' }

/**
 * The label shown for a stored department id, for any department, including
 * ones added later: underscores, hyphens and spaces separate words, each
 * word starts with a capital, and known acronyms are written in capitals
 * ("customer_support" is "Customer Support", "it" is "IT"). Display only:
 * forms, filters and requests keep sending the stored id.
 */
export function formatDepartment(id: string): string {
  return id
    .trim()
    .split(/[\s_-]+/)
    .filter(Boolean)
    .map((word) => {
      const lower = word.toLowerCase()
      return DEPARTMENT_ACRONYMS[lower] ?? lower.charAt(0).toUpperCase() + lower.slice(1)
    })
    .join(' ')
}

// the backend's known upload messages (docs/decisions/0013) and what to show
// for each; any other text is never displayed
const UPLOAD_DETAILS: Record<string, string> = {
  'File was blocked by malware scanning':
    'The antivirus blocked this file. It was not stored.',
  'File could not be scanned. Try again later.':
    'The antivirus could not check the file right now. Nothing was stored; try again later.',
  'Uploads are not available': 'Uploads are not available right now. Nothing was stored.',
  'File exceeds the maximum upload size': 'The file is larger than 25 MB.',
  'Unsupported file type': 'Choose a PDF, TXT, CSV, DOCX, XLSX or PPTX file.',
  'Not a valid PDF': 'The file is not a valid PDF.',
  'Not a valid Office file': 'The file is not a valid Word, Excel or PowerPoint file.',
  'Text files must be UTF-8': 'Text and CSV files must be saved as UTF-8.',
  'Text files cannot contain binary data': 'The text file contains binary data.',
  'File is empty': 'The file is empty.',
  'File is required': 'Choose a file to upload.',
  'File name is missing': 'The file needs a name.',
  'File name is too long': 'The file name is too long.',
  'File name contains invalid characters': 'The file name contains invalid characters.',
  'Invalid owning department': 'Enter a valid department.',
  'Invalid access rules': 'One of the access rules is not valid.',
}

/** What to tell the uploader when an upload fails. Only known backend
 *  messages are translated; nothing from the response is shown as is. */
export function describeUploadError(error: unknown): LoadProblem {
  if (error instanceof ApiError) {
    if (error.kind === 'no-token' || error.status === 401) {
      return { message: 'Your session has expired. Sign in again to upload.', action: 'sign-in' }
    }
    if (error.kind === 'network') {
      return { message: 'Could not reach the server. Check the documents list before trying again.', action: 'retry' }
    }
    if (error.status === 403) {
      return {
        message:
          'You are not allowed to upload into this department or with these access rules.',
        action: null,
      }
    }
    const known = error.detail ? UPLOAD_DETAILS[error.detail] : undefined
    if (known) return { message: known, action: error.status === 503 ? 'retry' : null }
    if (error.status === 413) return { message: UPLOAD_DETAILS['File exceeds the maximum upload size'], action: null }
  }
  return { message: 'The upload failed. Check the documents list before trying again.', action: 'retry' }
}

export function describeLoadError(error: unknown): LoadProblem {
  if (error instanceof ApiError) {
    if (error.kind === 'no-token' || error.status === 401) {
      return { message: 'Your session has expired. Sign in again to see documents.', action: 'sign-in' }
    }
    if (error.status === 403) {
      return { message: 'You do not have access to documents.', action: null }
    }
  }
  return { message: 'Could not load documents. Please try again.', action: 'retry' }
}

/** A failed approval or rejection; `reload` asks the screen to fetch the
 *  list again because the document changed or disappeared meanwhile. */
export type ReviewProblem = LoadProblem & { reload: boolean }

/** What to tell a Super Admin when approving or rejecting fails
 *  (docs/decisions/0017). Only the status is used, never the body. */
export function describeReviewError(error: unknown): ReviewProblem {
  if (error instanceof ApiError) {
    if (error.kind === 'no-token' || error.status === 401) {
      return { message: 'Your session has expired. Sign in again to review documents.', action: 'sign-in', reload: false }
    }
    if (error.kind === 'network') {
      return { message: 'Could not reach the server. Check the documents list before trying again.', action: null, reload: false }
    }
    if (error.status === 403) {
      return { message: 'Only a Super Admin can approve or reject documents.', action: null, reload: false }
    }
    if (error.status === 404) {
      return { message: 'This document no longer exists. The list has been refreshed.', action: null, reload: true }
    }
    if (error.status === 409) {
      return { message: 'This document has already been reviewed. The list has been refreshed.', action: null, reload: true }
    }
  }
  return { message: 'The review could not be completed. Check the documents list before trying again.', action: null, reload: true }
}

// the backend's fixed deletion messages, translated (docs/decisions/0020)
const DELETION_DETAILS: Record<string, string> = {
  'A reason is required': 'Enter a reason.',
  'The reason is too long': 'Keep the reason under 500 characters.',
  'Deletion already requested': 'Deletion has already been requested for this document.',
  'The request or document is no longer in that state': 'This was already changed by someone else. The list has been refreshed.',
  'The purge is already in progress': 'Permanent deletion is already in progress.',
  'Too many deletion requests. Try again later.': 'You have made several requests in a short time. Try again in a few minutes.',
  'Document storage is not available': 'Document storage is not available right now.',
  'The stored file is missing': 'The stored file is missing. Contact a Super Admin.',
}

/** Safe text for a failed download, deletion, request, restore or purge. */
export function describeDeletionError(error: unknown, fallback: string): LoadProblem {
  if (error instanceof ApiError) {
    if (error.kind === 'no-token' || error.status === 401) {
      return { message: 'Your session has expired. Sign in again.', action: 'sign-in' }
    }
    if (error.kind === 'network') return { message: 'Could not reach the server.', action: null }
    if (error.status === 403) return { message: 'You are not allowed to do this.', action: null }
    if (error.status === 404) return { message: 'This document is no longer available.', action: null }
    if (error.detail && DELETION_DETAILS[error.detail]) return { message: DELETION_DETAILS[error.detail], action: null }
    if (error.status === 429) return { message: DELETION_DETAILS['Too many deletion requests. Try again later.'], action: null }
  }
  return { message: fallback, action: null }
}

/** What a purge error code means, without internal details. */
export const PURGE_ERROR_LABELS: Record<string, string> = {
  storage_unavailable: 'Storage was not reachable',
  verification_failed: 'The file could not be confirmed as deleted',
  ledger_unavailable: 'The purge record could not be written',
  database_error: 'The database was not reachable',
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('en-AU', {
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}
