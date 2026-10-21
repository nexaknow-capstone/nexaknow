import type { DocumentStatus } from '../api/documents'
import { ApiError } from '../api/http'

/** Readable labels for the backend's statuses; the values stay as sent. */
export const STATUS_LABELS: Record<DocumentStatus, string> = {
  pending_approval: 'Pending approval',
  approved: 'Approved',
  rejected: 'Rejected',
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
