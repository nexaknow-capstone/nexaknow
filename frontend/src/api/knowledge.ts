import { ApiError, apiGet, apiPost } from './http'
import { isDocumentId } from './documents'

/**
 * Whether approved documents are available to the Copilot (GET
 * /knowledge/status, docs/decisions/0022). The backend reports only the
 * documents this person may see. Problems are fixed codes, never internal
 * details.
 */
export type IndexState = 'queued' | 'indexing' | 'indexed' | 'failed' | 'not_indexable'

export type IndexProblem =
  | 'extraction_failed'
  | 'no_text'
  | 'too_large'
  | 'embeddings_unavailable'
  | 'storage_unavailable'

export type DocumentIndex = { state: IndexState; problem: IndexProblem | null }

export type KnowledgeStatus = {
  /** False while no embedding provider is configured: documents stay queued. */
  providerConfigured: boolean
  documents: Map<string, DocumentIndex>
}

const STATES: readonly string[] = ['queued', 'indexing', 'indexed', 'failed', 'not_indexable']
const PROBLEMS: readonly string[] = [
  'extraction_failed', 'no_text', 'too_large', 'embeddings_unavailable', 'storage_unavailable',
]

type GetToken = () => Promise<string | null>

export async function knowledgeStatus(getToken: GetToken): Promise<KnowledgeStatus> {
  const body = await apiGet('/knowledge/status', getToken)
  const raw = body as Record<string, unknown> | null
  if (typeof raw !== 'object' || raw === null || typeof raw.provider_configured !== 'boolean' || !Array.isArray(raw.documents)) {
    throw malformed()
  }
  const documents = new Map<string, DocumentIndex>()
  for (const item of raw.documents) {
    const [id, index] = toIndex(item)
    documents.set(id, index)
  }
  return { providerConfigured: raw.provider_configured, documents }
}

/** Queues an approved document for indexing again (Super Admin only; audited). */
export async function reindexDocument(getToken: GetToken, documentId: string): Promise<DocumentIndex> {
  if (!isDocumentId(documentId)) throw malformed()
  return toIndex(await apiPost(`/knowledge/documents/${documentId}/reindex`, getToken))[1]
}

function toIndex(item: unknown): [string, DocumentIndex] {
  const d = item as Record<string, unknown>
  if (
    typeof d !== 'object' || d === null ||
    typeof d.document_id !== 'string' || !isDocumentId(d.document_id) ||
    typeof d.state !== 'string' || !STATES.includes(d.state) ||
    (d.problem !== null && (typeof d.problem !== 'string' || !PROBLEMS.includes(d.problem)))
  ) {
    throw malformed()
  }
  return [d.document_id, { state: d.state as IndexState, problem: d.problem as IndexProblem | null }]
}

function malformed(): ApiError {
  return new ApiError('invalid-response', null, 'Unexpected response from the server.')
}
