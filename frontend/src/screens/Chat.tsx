import { useState } from 'react'
import { Button } from '../components/Button'
import { LiveRegion } from '../components/LiveRegion'
import { mockApi, ApiError } from '../api/mock'
import type { Answer } from '../api/types'
import { useAuth } from '../auth/useAuth'

/** Shown for any authorization failure. Deliberately says nothing about why,
 *  which department owns the material, or whether a document exists. */
const DENIED = 'I don\u2019t have the information required to answer this question.'


/** Starter prompts for an empty conversation. Scoped to what the asker can
 *  reach, so nobody is invited to ask a question that will be refused. */
function suggestionsFor(department?: string): string[] {
  const first =
    department === 'Finance'
      ? 'What was the Q3 infrastructure budget?'
      : 'What does the security policy say about handling company data?'

  return [
    first,
    'How long do new staff have to complete security training?',
    'Summarise the employee handbook.',
  ]
}

type Message =
  | { role: 'user'; text: string }
  | { role: 'assistant'; answer: Answer }

export function Chat() {
  const { user } = useAuth()
  const [messages, setMessages] = useState<Message[]>([])
  const [pending, setPending] = useState(false)
  const [draft, setDraft] = useState('')

  async function send(question: string) {
    setMessages((m) => [...m, { role: 'user', text: question }])
    setPending(true)

    const asker = {
      role: user?.role ?? 'employee',
      department: user?.department ?? '',
    }

    let answer: Answer
    try {
      answer = await mockApi.ask(question, asker)
    } catch (err) {
      const denied = err instanceof ApiError && err.status === 403
      answer = {
        text: denied
          ? DENIED
          : 'Something went wrong. Please try again.',
        citations: [],
        denied,
      }
    }

    setMessages((m) => [...m, { role: 'assistant', answer }])
    setPending(false)
  }

  return (
    <div className="flex flex-col gap-4">
      <LiveRegion label="Conversation">
        <div className="flex flex-col gap-4">
          {messages.map((m, i) =>
            m.role === 'user' ? (
              <p
                key={i}
                className="ml-auto w-fit max-w-lg rounded-md bg-brand px-4 py-2 text-white"
              >
                {m.text}
              </p>
            ) : (
              <div
                key={i}
                className="w-fit max-w-lg rounded-md border border-line bg-white px-4 py-3"
              >
                <p>{m.answer.text}</p>

                {m.answer.citations.length > 0 && (
                  <div className="mt-3 border-t border-line pt-2">
                    <p className="text-xs font-semibold uppercase tracking-wide text-faint">
                      Grounded in
                    </p>
                    <ul className="mt-1 flex flex-col gap-1">
                      {m.answer.citations.map((c) => (
                        <li key={c.id}>
                          <button
                            type="button"
                            className="text-left text-sm text-brand underline"
                          >
                            <span className="sr-only">Source {c.id}: </span>
                            {c.document}
                            <span className="text-faint"> {c.page}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )
          )}
        </div>
      </LiveRegion>

      {messages.length === 0 && (
        <div className="flex flex-col items-center gap-6 py-10 text-center">
          <div>
            <h2 className="text-xl font-semibold">Ask about your documents</h2>
            <p className="mx-auto mt-2 max-w-md text-sm text-muted">
              Answers come from documents you have access to, and cite the
              sources they came from.
            </p>
          </div>

          <ul className="grid w-full max-w-3xl gap-3 sm:grid-cols-3">
            {suggestionsFor(user?.department).map((prompt) => (
              <li key={prompt}>
                <button
                  type="button"
                  onClick={() => send(prompt)}
                  className="h-full w-full rounded-md border border-line bg-white p-4 text-left text-sm hover:border-brand hover:bg-brand-soft"
                >
                  {prompt}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {pending && <p className="text-muted text-sm">Searching documents…</p>}

      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (!draft.trim() || pending) return
          send(draft)
          setDraft('')
        }}
        className="flex gap-2"
      >
        <label htmlFor="question" className="sr-only">
          Ask a question about your documents
        </label>
        <input
          id="question"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Ask about your documents…"
          className="flex-1 rounded-md border border-line px-3 py-2 text-sm min-h-11"
        />
        <Button type="submit">Send</Button>
      </form>
    </div>
  )
}
