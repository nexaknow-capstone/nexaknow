import { useEffect, useState } from 'react'
import { Button } from '../components/Button'
import { LiveRegion } from '../components/LiveRegion'
import { ApiError } from '../api/http'
import { askCopilot, copilotConfigured, type CopilotAnswer } from '../api/copilot'
import { downloadDocument } from '../api/deletion'
import { useAuth } from '../auth/useAuth'

const MAX_QUESTION = 2000

type Message =
  | { role: 'user'; text: string }
  | { role: 'assistant'; answer: CopilotAnswer }
  | { role: 'error'; text: string; signIn: boolean }

type Availability = 'checking' | 'available' | 'not-configured' | 'unknown'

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
    if (error.status === 422) return { text: 'Please enter a shorter question.', signIn: false }
    if (error.kind === 'network') return { text: 'Could not reach the server.', signIn: false }
  }
  return { text: 'Something went wrong. Please try again.', signIn: false }
}

/**
 * The Copilot (docs/decisions/0022). Questions go to the backend, which
 * answers only from the documents this person may see and cites them; when
 * the evidence is not enough it says so instead of guessing. Nothing here
 * decides access, and no answer or source is ever made up in the browser.
 */
export function Chat() {
  const { getToken, signOut } = useAuth()
  const [messages, setMessages] = useState<Message[]>([])
  const [pending, setPending] = useState(false)
  const [draft, setDraft] = useState('')
  const [availability, setAvailability] = useState<Availability>('checking')

  useEffect(() => {
    let cancelled = false
    copilotConfigured(getToken)
      .then((configured) => { if (!cancelled) setAvailability(configured ? 'available' : 'not-configured') })
      .catch(() => { if (!cancelled) setAvailability('unknown') })
    return () => { cancelled = true }
  }, [getToken])

  async function send(question: string) {
    if (pending) return
    setMessages((m) => [...m, { role: 'user', text: question }])
    setPending(true)
    try {
      const answer = await askCopilot(getToken, question)
      setMessages((m) => [...m, { role: 'assistant', answer }])
    } catch (error: unknown) {
      setMessages((m) => [...m, { role: 'error', ...describe(error) }])
    } finally {
      setPending(false)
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
    <div className="flex flex-col gap-4">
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
            ) : (
              <div key={i} className="w-fit max-w-2xl rounded-md border border-line bg-white px-4 py-3">
                <p className={m.answer.grounded ? '' : 'text-muted'}>{m.answer.text}</p>
                {m.answer.sources.length > 0 && (
                  <div className="mt-3 border-t border-line pt-2">
                    <p className="text-xs font-semibold uppercase tracking-wide text-faint">Sources</p>
                    <ol className="mt-1 flex flex-col gap-2">
                      {m.answer.sources.map((s) => (
                        <li key={s.number} className="text-sm">
                          <button
                            type="button"
                            onClick={() => openSource(s.documentId, s.filename)}
                            className="text-left text-brand underline"
                          >
                            [{s.number}] {s.filename}
                          </button>
                          {s.location && <span className="text-faint"> · {s.location}</span>}
                          <blockquote className="mt-1 border-l-2 border-line pl-2 text-xs text-muted">
                            {s.excerpt}
                          </blockquote>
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
            Answers come only from approved documents you have access to, with their sources. If
            the documents do not answer the question, the Copilot says so instead of guessing.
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
            placeholder="Ask about your documents…"
            className="min-h-11 flex-1 rounded-md border border-line px-3 py-2 text-sm"
          />
          <Button type="submit" disabled={pending || !draft.trim() || tooLong}>
            {pending ? 'Asking…' : 'Send'}
          </Button>
        </div>
        {tooLong && <p className="text-xs text-deny">Questions can be at most {MAX_QUESTION} characters.</p>}
      </form>
    </div>
  )
}
