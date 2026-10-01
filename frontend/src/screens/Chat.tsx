import { useState } from 'react'
import { LiveRegion } from '../components/LiveRegion'
import { RestrictedChip } from '../components/RestrictedChip'
import { mockApi } from '../api/mock'
import type { Answer } from '../api/types'
import { Button } from '../components/Button'

type Message =
  | { role: 'user'; text: string }
  | { role: 'assistant'; answer: Answer }

export function Chat() {
    const [messages, setMessages] = useState<Message[]>([])
  const [pending, setPending] = useState(false)
    const [draft, setDraft] = useState('')

  async function send(question: string) {
    setMessages((m) => [...m, { role: 'user', text: question }])
    setPending(true)
    const answer = await mockApi.ask(question)
    setMessages((m) => [...m, { role: 'assistant', answer }])
    setPending(false)
  }

  return (
    <div className="flex flex-col gap-4">
      <LiveRegion label="Conversation">
        {messages.map((m, i) =>
          m.role === 'user' ? (
            <p key={i} className="ml-auto max-w-lg rounded-md bg-brand px-4 py-2 text-white">
              {m.text}
            </p>
          ) : (
            <div key={i} className="max-w-lg rounded-md border border-line bg-white px-4 py-3">
              {m.answer.denied && (
                <div className="mb-2">
                  <RestrictedChip detail={m.answer.deniedReason} />
                </div>
              )}
              <p>{m.answer.text}</p>
            </div>
          )
        )}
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