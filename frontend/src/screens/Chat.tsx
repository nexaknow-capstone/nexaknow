import { useCallback, useEffect, useState } from 'react'
import { Button } from '../components/Button'
import { LiveRegion } from '../components/LiveRegion'
import { ApiError } from '../api/http'
import {
  askCopilot,
  copilotConfigured,
  deleteConversation,
  listConversations,
  openConversation,
  type AnswerMode,
  type ConversationSummary,
  type HistoryMessage,
} from '../api/copilot'
import { downloadDocument } from '../api/deletion'
import { useAuth } from '../auth/useAuth'

const MAX_QUESTION = 2000

type Source = { number: number; documentId: string; filename: string; location: string | null; excerpt?: string }

type Message =
  | { role: 'user'; text: string }
  | { role: 'assistant'; text: string; grounded: boolean; sources: Source[]; mode: AnswerMode }
  | { role: 'hidden' }
  | { role: 'error'; text: string; signIn: boolean }

type Availability = 'checking' | 'available' | 'not-configured' | 'unknown'

type ConversationList =
  | { kind: 'loading' }
  | { kind: 'ready'; items: ConversationSummary[] }
  | { kind: 'error' }

function describe(error: unknown): { text: string; signIn: boolean } {
  if (error instanceof ApiError) {
    if (error.kind === 'no-token' || error.status === 401) {
      return { text: 'Your session has expired. Sign in again.', signIn: true }
    }
    if (error.status === 429) {
      return { text: 'You have asked many questions in the last hour. Please try again later.', signIn: false }
    }
    if (error.status === 503 && error.detail === 'The Copilot is not configured') {
      return { text: 'The Copilot is not configured yet. An administrator needs to add the AI provider settings.', signIn: false }
    }
    if (error.status === 503) {
      return { text: 'The Copilot is temporarily unavailable. Please try again in a few minutes.', signIn: false }
    }
    if (error.status === 404) {
      return { text: 'This conversation no longer exists. Start a new one.', signIn: false }
    }
    if (error.status === 422) return { text: 'Please enter a shorter question.', signIn: false }
    if (error.kind === 'network') return { text: 'Could not reach the server.', signIn: false }
  }
  return { text: 'Something went wrong. Please try again.', signIn: false }
}

function fromHistory(message: HistoryMessage): Message {
  if (message.speaker === 'user') return { role: 'user', text: message.text }
  if (message.hidden) return { role: 'hidden' }
  return { role: 'assistant', text: message.text, grounded: message.grounded, sources: message.sources, mode: message.mode }
}

/**
 * The Copilot (docs/decisions/0022, 0024, 0026). Questions go to the
 * backend, which answers questions about the organization only from the
 * documents this person may see and cites them; when the evidence is not
 * enough it says so instead of guessing. Greetings and general questions get
 * a general answer, labelled as not coming from the documents.
 * Conversations are kept per person and can be reopened, continued and
 * deleted; an earlier answer whose source this person can no longer see is
 * shown as hidden. Nothing here decides access, and no answer or source is
 * ever made up in the browser.
 */
export function Chat() {
  const { getToken, signOut } = useAuth()
  const [messages, setMessages] = useState<Message[]>([])
  const [pending, setPending] = useState(false)
  const [draft, setDraft] = useState('')
  const [availability, setAvailability] = useState<Availability>('checking')
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [conversations, setConversations] = useState<ConversationList>({ kind: 'loading' })

  useEffect(() => {
    let cancelled = false
    copilotConfigured(getToken)
      .then((configured) => { if (!cancelled) setAvailability(configured ? 'available' : 'not-configured') })
      .catch(() => { if (!cancelled) setAvailability('unknown') })
    return () => { cancelled = true }
  }, [getToken])

  const refreshConversations = useCallback(async () => {
    try {
      setConversations({ kind: 'ready', items: await listConversations(getToken) })
    } catch {
      setConversations({ kind: 'error' })
    }
  }, [getToken])

  // loaded once here; asking and deleting refresh it explicitly
  useEffect(() => {
    refreshConversations()
  }, [refreshConversations])

  async function send(question: string) {
    if (pending) return
    setMessages((m) => [...m, { role: 'user', text: question }])
    setPending(true)
    try {
      const answer = await askCopilot(getToken, question, conversationId)
      setConversationId(answer.conversationId)
      setMessages((m) => [...m, { role: 'assistant', text: answer.text, grounded: answer.grounded, sources: answer.sources, mode: answer.mode }])
      await refreshConversations()
    } catch (error: unknown) {
      const problem = describe(error)
      // the conversation was deleted elsewhere: the next question starts a new one
      if (error instanceof ApiError && error.status === 404) setConversationId(null)
      setMessages((m) => [...m, { role: 'error', ...problem }])
    } finally {
      setPending(false)
    }
  }

  async function open(id: string) {
    if (pending) return
    setPending(true)
    try {
      const conversation = await openConversation(getToken, id)
      setConversationId(conversation.id)
      setMessages(conversation.messages.map(fromHistory))
    } catch (error: unknown) {
      setMessages([{ role: 'error', ...describe(error) }])
      setConversationId(null)
    } finally {
      setPending(false)
    }
  }

  function startNew() {
    if (pending) return
    setConversationId(null)
    setMessages([])
  }

  async function remove(id: string) {
    try {
      await deleteConversation(getToken, id)
      if (id === conversationId) startNew()
      await refreshConversations()
    } catch (error: unknown) {
      setMessages((m) => [...m, { role: 'error', ...describe(error) }])
    }
  }

  async function openSource(documentId: string, filename: string) {
    try {
      const blob = await downloadDocument(getToken, documentId)
      const url = URL.createObjectURL(blob)
      const link = window.document.createElement('a')
      link.href = url
      link.download = filename
      link.click()
      URL.revokeObjectURL(url)
    } catch (error: unknown) {
      setMessages((m) => [...m, { role: 'error', ...describe(error) }])
    }
  }

  if (availability === 'not-configured') {
    return (
      <div role="status" className="mx-auto flex max-w-md flex-col gap-2 py-10 text-center">
        <h2 className="text-xl font-semibold">The Copilot is not available yet</h2>
        <p className="text-sm text-muted">
          It has not been connected to an AI provider. Documents are still stored, reviewed and
          protected; an administrator needs to add the AI settings before questions can be answered.
        </p>
      </div>
    )
  }

  const tooLong = draft.trim().length > MAX_QUESTION

  return (
    <div className="grid grid-cols-1 gap-6 md:grid-cols-[15rem_1fr]">
      <ConversationPanel
        list={conversations}
        currentId={conversationId}
        disabled={pending}
        onNew={startNew}
        onOpen={open}
        onDelete={remove}
      />

      <div className="flex min-w-0 flex-col gap-4">
        <LiveRegion label="Conversation">
          <div className="flex flex-col gap-4">
            {messages.map((m, i) =>
              m.role === 'user' ? (
                <p key={i} className="ml-auto w-fit max-w-lg rounded-md bg-brand px-4 py-2 text-white">
                  {m.text}
                </p>
              ) : m.role === 'error' ? (
                <div key={i} role="alert" className="flex w-fit max-w-lg flex-wrap items-center gap-2 rounded-md border border-deny bg-white px-4 py-3">
                  <p className="text-sm text-deny">{m.text}</p>
                  {m.signIn && <Button variant="secondary" onClick={signOut}>Sign in again</Button>}
                </div>
              ) : m.role === 'hidden' ? (
                <p key={i} className="w-fit max-w-2xl rounded-md border border-line bg-paper px-4 py-3 text-sm text-muted">
                  This answer is hidden because a document it used is no longer available to you.
                </p>
              ) : (
                <div key={i} className="w-fit max-w-2xl rounded-md border border-line bg-white px-4 py-3">
                  {m.mode === 'general' && (
                    <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-faint">
                      General answer · not from your documents
                    </p>
                  )}
                  <p className={`whitespace-pre-line ${m.grounded || m.mode === 'general' ? '' : 'text-muted'}`}>{m.text}</p>
                  {m.sources.length > 0 && (
                    <div className="mt-3 border-t border-line pt-2">
                      <p className="text-xs font-semibold uppercase tracking-wide text-faint">Sources</p>
                      <ol className="mt-1 flex flex-col gap-2">
                        {m.sources.map((s) => (
                          <li key={s.number} className="text-sm">
                            <button
                              type="button"
                              onClick={() => openSource(s.documentId, s.filename)}
                              className="text-left text-brand underline"
                            >
                              [{s.number}] {s.filename}
                            </button>
                            {s.location && <span className="text-faint"> · {s.location}</span>}
                            {s.excerpt && (
                              <blockquote className="mt-1 border-l-2 border-line pl-2 text-xs text-muted">
                                {s.excerpt}
                              </blockquote>
                            )}
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}
                </div>
              )
            )}
          </div>
        </LiveRegion>

        {messages.length === 0 && (
          <div className="flex flex-col items-center gap-2 py-10 text-center">
            <h2 className="text-xl font-semibold">Ask about your documents</h2>
            <p className="mx-auto max-w-md text-sm text-muted">
              Ask in any language. Questions about your organization are answered only from approved
              documents you have access to, with their sources. If the documents do not answer them,
              the Copilot says so instead of guessing. General questions get a general answer, marked
              as not coming from your documents.
            </p>
            {availability === 'unknown' && (
              <p className="text-xs text-muted">The Copilot's status could not be checked; you can still try.</p>
            )}
          </div>
        )}

        {pending && <p className="text-sm text-muted">Searching your documents…</p>}

        <form
          onSubmit={(e) => {
            e.preventDefault()
            const question = draft.trim()
            if (!question || pending || tooLong) return
            send(question)
            setDraft('')
          }}
          className="flex flex-col gap-1"
        >
          <div className="flex gap-2">
            <label htmlFor="question" className="sr-only">Ask a question about your documents</label>
            <input
              id="question"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder={conversationId ? 'Ask a follow-up question…' : 'Ask about your documents…'}
              className="min-h-11 flex-1 rounded-md border border-line px-3 py-2 text-sm"
            />
            <Button type="submit" disabled={pending || !draft.trim() || tooLong}>
              {pending ? 'Asking…' : 'Send'}
            </Button>
          </div>
          {tooLong && <p className="text-xs text-deny">Questions can be at most {MAX_QUESTION} characters.</p>}
        </form>
      </div>
    </div>
  )
}

const DATE = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

/** The person's own conversations; deleting one asks for confirmation. */
function ConversationPanel({
  list,
  currentId,
  disabled,
  onNew,
  onOpen,
  onDelete,
}: {
  list: ConversationList
  currentId: string | null
  disabled: boolean
  onNew: () => void
  onOpen: (id: string) => void
  onDelete: (id: string) => Promise<void>
}) {
  const [confirming, setConfirming] = useState<string | null>(null)

  return (
    <nav aria-label="Conversations" className="flex flex-col gap-3">
      <Button variant="secondary" onClick={onNew} disabled={disabled}>New conversation</Button>
      {list.kind === 'loading' && <p className="text-xs text-muted">Loading conversations…</p>}
      {list.kind === 'error' && <p className="text-xs text-deny">Your conversations could not be loaded.</p>}
      {list.kind === 'ready' && list.items.length === 0 && (
        <p className="text-xs text-muted">Your conversations will appear here.</p>
      )}
      {list.kind === 'ready' && list.items.length > 0 && (
        <ul className="flex max-h-72 flex-col gap-1 overflow-y-auto md:max-h-[32rem]">
          {list.items.map((c) => (
            <li key={c.id} className={`rounded-md border px-2 py-2 ${c.id === currentId ? 'border-brand bg-white' : 'border-line'}`}>
              <button
                type="button"
                onClick={() => onOpen(c.id)}
                disabled={disabled}
                aria-current={c.id === currentId ? 'true' : undefined}
                className="block w-full text-left text-sm text-ink"
              >
                <span className="block truncate font-medium">{c.title}</span>
                <span className="block text-xs text-faint">{DATE.format(c.updatedAt)}</span>
              </button>
              {confirming === c.id ? (
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    className="text-xs font-semibold text-deny underline"
                    onClick={() => { setConfirming(null); onDelete(c.id) }}
                  >
                    Confirm delete
                  </button>
                  <button type="button" className="text-xs text-muted underline" onClick={() => setConfirming(null)}>
                    Cancel
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  className="mt-1 text-xs text-muted underline"
                  aria-label={`Delete conversation ${c.title}`}
                  onClick={() => setConfirming(c.id)}
                >
                  Delete
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </nav>
  )
}
