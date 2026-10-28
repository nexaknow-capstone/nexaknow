import { ApiError, apiDelete, apiGet, apiPostJson } from './http'
// document and conversation ids are both UUIDs
import { isDocumentId as isUuid } from './documents'

/**
 * The Copilot (POST /ai/ask, docs/decisions/0022) and its conversation
 * history (docs/decisions/0024). The backend decides which documents the
 * caller may draw on, and which earlier answers they may still see, from the
 * session token alone; nothing about role or department is sent from here.
 */
export type CopilotSource = {
  number: number
  documentId: string
  filename: string
  location: string | null
  excerpt: string
}

/**
 * "documents": from the secure document path, grounded or a refusal.
 * "general": a conversational answer that does not come from documents and
 * is never grounded (docs/decisions/0026).
 */
export type AnswerMode = 'documents' | 'general'

export type CopilotAnswer = {
  conversationId: string
  text: string
  /** False when no supported answer was found: the text is a refusal. */
  grounded: boolean
  sources: CopilotSource[]
  mode: AnswerMode
}

export type ConversationSummary = {
  id: string
  title: string
  updatedAt: Date
}

/** A source of a reopened answer: no excerpt, since none is stored. */
export type HistorySource = Omit<CopilotSource, 'excerpt'>

export type HistoryMessage =
  | { speaker: 'user'; text: string }
  | { speaker: 'assistant'; hidden: true }
  | { speaker: 'assistant'; hidden: false; text: string; grounded: boolean; sources: HistorySource[]; mode: AnswerMode }

export type Conversation = {
  id: string
  title: string
  messages: HistoryMessage[]
}

type GetToken = () => Promise<string | null>

export async function copilotConfigured(getToken: GetToken): Promise<boolean> {
  const body = await apiGet('/ai/status', getToken)
  const configured = (body as { configured?: unknown } | null)?.configured
  if (typeof configured !== 'boolean') throw malformed()
  return configured
}

/** Asks in a new conversation, or continues one of the caller's own. */
export async function askCopilot(
  getToken: GetToken,
  question: string,
  conversationId: string | null = null
): Promise<CopilotAnswer> {
  if (conversationId !== null && !isUuid(conversationId)) throw malformed()
  const request = conversationId === null ? { question } : { question, conversation_id: conversationId }
  const body = await apiPostJson('/ai/ask', request, getToken)
  if (typeof body !== 'object' || body === null) throw malformed()
  const raw = body as Record<string, unknown>
  if (
    typeof raw.answer !== 'string' || typeof raw.grounded !== 'boolean' || !Array.isArray(raw.sources) ||
    !isMode(raw.mode) ||
    typeof raw.conversation_id !== 'string' || !isUuid(raw.conversation_id)
  ) {
    throw malformed()
  }
  const sources = raw.sources.map((item): CopilotSource => {
    const s = toSource(item)
    if (typeof (item as Record<string, unknown>).excerpt !== 'string') throw malformed()
    return { ...s, excerpt: (item as Record<string, unknown>).excerpt as string }
  })
  // a refusal never carries sources
  if (!raw.grounded && sources.length > 0) throw malformed()
  // a general answer is never grounded and never has sources
  if (raw.mode === 'general' && raw.grounded) throw malformed()
  return { conversationId: raw.conversation_id, text: raw.answer, grounded: raw.grounded, sources, mode: raw.mode }
}

/** The caller's own conversations, most recently active first. */
export async function listConversations(getToken: GetToken): Promise<ConversationSummary[]> {
  const body = await apiGet('/ai/conversations', getToken)
  if (!Array.isArray(body)) throw malformed()
  return body.map((item) => {
    const raw = item as Record<string, unknown>
    if (
      typeof raw !== 'object' || raw === null || typeof raw.id !== 'string' || !isUuid(raw.id) ||
      typeof raw.title !== 'string' || typeof raw.updated_at !== 'string'
    ) {
      throw malformed()
    }
    const updatedAt = new Date(raw.updated_at)
    if (Number.isNaN(updatedAt.getTime())) throw malformed()
    return { id: raw.id, title: raw.title, updatedAt }
  })
}

/** One of the caller's conversations; answers they may no longer see come back hidden. */
export async function openConversation(getToken: GetToken, id: string): Promise<Conversation> {
  if (!isUuid(id)) throw malformed()
  const body = await apiGet(`/ai/conversations/${id}`, getToken)
  const raw = body as Record<string, unknown> | null
  if (typeof raw !== 'object' || raw === null || raw.id !== id || typeof raw.title !== 'string' || !Array.isArray(raw.messages)) {
    throw malformed()
  }
  const messages = raw.messages.map((item): HistoryMessage => {
    const m = item as Record<string, unknown>
    if (typeof m !== 'object' || m === null) throw malformed()
    if (m.speaker === 'user' && typeof m.text === 'string') return { speaker: 'user', text: m.text }
    if (m.speaker !== 'assistant' || typeof m.hidden !== 'boolean') throw malformed()
    if (m.hidden) return { speaker: 'assistant', hidden: true }
    if (typeof m.text !== 'string' || typeof m.grounded !== 'boolean' || !Array.isArray(m.sources)) throw malformed()
    if (!isMode(m.mode) || (m.mode === 'general' && (m.grounded || m.sources.length > 0))) throw malformed()
    return { speaker: 'assistant', hidden: false, text: m.text, grounded: m.grounded, sources: m.sources.map(toSource), mode: m.mode }
  })
  return { id, title: raw.title, messages }
}

/** Deletes one of the caller's conversations (audited by the backend). */
export async function deleteConversation(getToken: GetToken, id: string): Promise<void> {
  if (!isUuid(id)) throw malformed()
  await apiDelete(`/ai/conversations/${id}`, getToken)
}

function isMode(value: unknown): value is AnswerMode {
  return value === 'documents' || value === 'general'
}

function toSource(item: unknown): HistorySource {
  const s = item as Record<string, unknown>
  if (
    typeof s !== 'object' || s === null ||
    typeof s.number !== 'number' || typeof s.document_id !== 'string' || !isUuid(s.document_id) ||
    typeof s.filename !== 'string' || (s.location !== null && typeof s.location !== 'string')
  ) {
    throw malformed()
  }
  return { number: s.number, documentId: s.document_id, filename: s.filename, location: s.location as string | null }
}

function malformed(): ApiError {
  return new ApiError('invalid-response', null, 'Unexpected response from the server.')
}
