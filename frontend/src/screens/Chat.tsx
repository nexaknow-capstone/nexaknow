import { useState } from 'react'
import { Button } from '../components/Button'
import { LiveRegion } from '../components/LiveRegion'
import { RestrictedChip } from '../components/RestrictedChip'
import { mockApi } from '../api/mock'
import type { Answer } from '../api/types'
import { useAuth } from '../auth/AuthContext'

type Message =
  | { role: 'user'; text: string }
  | { role: 'assistant'; answer: Answer }

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [pending, setPending] = useState(false)
  const [draft, setDraft] = useState('')
    const { user } = useAuth()

  async function send(question: string) {
    setMessages((m) => [...m, { role: 'user', text: question }])
    setPending(true)
        const answer = await mockApi.ask(question, {
      role: user?.role ?? 'employee',
      department: user?.department ?? '',
    })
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
                {m.answer.denied && (
                  <div className="mb-2">
                    <RestrictedChip detail={m.answer.deniedReason} />
                  </div>
                )}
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