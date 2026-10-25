import { ApiError, apiGet, apiPostJson } from './http'
import { isDocumentId } from './documents'

/**
 * The Copilot (POST /ai/ask, docs/decisions/0022). The backend decides which
 * documents the caller may draw on, from the session token alone; nothing
 * about role or department is sent from here.
 */
export type CopilotSource = {
  number: number
  documentId: string
  filename: string
  location: string | null
  excerpt: string
}

export type CopilotAnswer = {
  text: string
  /** False when no supported answer was found: the text is a refusal. */
  grounded: boolean
  sources: CopilotSource[]
}

type GetToken = () => Promise<string | null>

export async function copilotConfigured(getToken: GetToken): Promise<boolean> {
  const body = await apiGet('/ai/status', getToken)
  const configured = (body as { configured?: unknown } | null)?.configured
  if (typeof configured !== 'boolean') throw malformed()
  return configured
}

export async function askCopilot(getToken: GetToken, question: string): Promise<CopilotAnswer> {
  const body = await apiPostJson('/ai/ask', { question }, getToken)
  if (typeof body !== 'object' || body === null) throw malformed()
  const raw = body as Record<string, unknown>
  if (typeof raw.answer !== 'string' || typeof raw.grounded !== 'boolean' || !Array.isArray(raw.sources)) {
    throw malformed()
  }
  const sources = raw.sources.map((item): CopilotSource => {
    const s = item as Record<string, unknown>
    if (
      typeof s.number !== 'number' || typeof s.document_id !== 'string' || !isDocumentId(s.document_id) ||
      typeof s.filename !== 'string' || typeof s.excerpt !== 'string' ||
      (s.location !== null && typeof s.location !== 'string')
    ) {
      throw malformed()
    }
    return {
      number: s.number, documentId: s.document_id, filename: s.filename,
      location: s.location as string | null, excerpt: s.excerpt,
    }
  })
  // a refusal never carries sources
  if (!raw.grounded && sources.length > 0) throw malformed()
  return { text: raw.answer, grounded: raw.grounded, sources }
}

function malformed(): ApiError {
  return new ApiError('invalid-response', null, 'Unexpected response from the server.')
}
