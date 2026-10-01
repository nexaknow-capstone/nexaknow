import { useState } from 'react'
import { LiveRegion } from '../components/LiveRegion'
import { RestrictedChip } from '../components/RestrictedChip'
import { mockApi } from '../api/mock'
import type { Answer } from '../api/types'

type Message =
  | { role: 'user'; text: string }
  | { role: 'assistant'; answer: Answer }

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [pending, setPending] = useState(false)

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

      <button
        type="button"
        onClick={() => send('What is the Q3 infrastructure budget?')}
        className="self-start rounded-md bg-brand px-4 py-2 text-sm font-semibold text-white"
      >
        Test: ask a question
      </button>
    </div>
  )
}