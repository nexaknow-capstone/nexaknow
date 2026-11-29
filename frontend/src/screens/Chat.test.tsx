import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { Chat } from './Chat'
import { EMPLOYEE, renderSignedIn } from './testSupport'

const ID = '6eaf0a18-7d4d-42ed-8228-3fad93da169d'
const CONVERSATION = '0f8b5c7e-3d55-4b8a-9a52-6b1d1c1f2a10'

function json(status: number, body: unknown) {
  return { status, ok: status >= 200 && status < 300, headers: new Headers({ 'Content-Type': 'application/json' }), json: async () => body }
}

function backend(handlers: Record<string, (init: RequestInit) => ReturnType<typeof json>>) {
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    const handler = handlers[`${init.method} ${url}`]
    if (!handler) throw new Error(`unexpected ${init.method} ${url}`)
    return handler(init)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function calls(fetchMock: ReturnType<typeof backend>) {
  return fetchMock.mock.calls as unknown as [string, RequestInit][]
}

const available = {
  'GET /api/ai/status': () => json(200, { configured: true }),
  'GET /api/ai/conversations': () => json(200, []),
}

const grounded = {
  conversation_id: CONVERSATION, answer: 'The travel budget is 5000 euros [1].', grounded: true, mode: 'documents',
  sources: [{ number: 1, document_id: ID, filename: 'Budget.pdf', location: 'page 2', excerpt: 'Travel budget: 5000' }],
}

async function ask(question: string) {
  fireEvent.change(await screen.findByLabelText('Ask a question about your documents'), { target: { value: question } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('Chat', () => {
  it('sends only the question and shows the grounded answer with its real sources', async () => {
    const fetchMock = backend({ ...available, 'POST /api/ai/ask': () => json(200, grounded) })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('What is the travel budget?')

    expect(await screen.findByText('The travel budget is 5000 euros [1].')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '[1] Budget.pdf' })).toBeInTheDocument()
    expect(screen.getByText('Travel budget: 5000')).toBeInTheDocument()
    const post = calls(fetchMock).find(([, i]) => i.method === 'POST')!
    // the browser never sends role or department; a first question starts a new conversation
    expect(JSON.parse(post[1].body as string)).toEqual({ question: 'What is the travel budget?' })
  })

  it('shows an honest refusal without sources', async () => {
    backend({
      ...available,
      'POST /api/ai/ask': () => json(200, { conversation_id: CONVERSATION, answer: 'I could not find enough information…', grounded: false, sources: [], mode: 'documents' }),
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('Peru leave policy?')

    expect(await screen.findByText('I could not find enough information…')).toBeInTheDocument()
    expect(screen.queryByText('Sources')).not.toBeInTheDocument()
  })

  it('says plainly when the Copilot is not configured, and offers no fake answers', async () => {
    backend({ ...available, 'GET /api/ai/status': () => json(200, { configured: false }) })

    renderSignedIn(<Chat />, { user: EMPLOYEE })

    expect(await screen.findByText('The Copilot is not available yet')).toBeInTheDocument()
    expect(screen.queryByLabelText('Ask a question about your documents')).not.toBeInTheDocument()
  })

  it.each([
    [429, { detail: 'Question limit reached. Try again later.' }, 'many questions in the last hour'],
    [503, { detail: 'The Copilot is temporarily unavailable' }, 'temporarily unavailable'],
  ])('explains a %i safely', async (status, body, message) => {
    backend({ ...available, 'POST /api/ai/ask': () => json(status, body) })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('Anything?')

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
  })

  it('rejects a reply that claims sources for a refusal', async () => {
    backend({
      ...available,
      'POST /api/ai/ask': () => json(200, { conversation_id: CONVERSATION, answer: 'x', grounded: false, mode: 'documents',
        sources: [{ number: 1, document_id: ID, filename: 'a.pdf', location: null, excerpt: 'y' }] }),
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('Anything?')

    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong')
  })

  // conversation history (docs/decisions/0024)

  it('continues the same conversation with a follow-up question', async () => {
    const fetchMock = backend({ ...available, 'POST /api/ai/ask': () => json(200, grounded) })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('What is the travel budget?')
    await screen.findByText('The travel budget is 5000 euros [1].')
    await ask('And in dollars?')

    await vi.waitFor(() => expect(calls(fetchMock).filter(([, i]) => i.method === 'POST')).toHaveLength(2))
    const second = calls(fetchMock).filter(([, i]) => i.method === 'POST')[1]
    expect(JSON.parse(second[1].body as string)).toEqual({ question: 'And in dollars?', conversation_id: CONVERSATION })
  })

  it('reopens a conversation and shows a hidden answer without its content', async () => {
    backend({
      ...available,
      'GET /api/ai/conversations': () => json(200, [{ id: CONVERSATION, title: 'Travel budget', updated_at: '2026-10-26T09:00:00Z' }]),
      [`GET /api/ai/conversations/${CONVERSATION}`]: () => json(200, {
        id: CONVERSATION, title: 'Travel budget',
        messages: [
          { speaker: 'user', text: 'What is the travel budget?', hidden: false, grounded: null, sources: [] },
          { speaker: 'assistant', text: null, hidden: true, grounded: null, sources: [], mode: 'documents' },
          { speaker: 'user', text: 'And the hotel limit?', hidden: false, grounded: null, sources: [] },
          { speaker: 'assistant', text: 'Hotels up to 150 euros [1].', hidden: false, grounded: true, mode: 'documents',
            sources: [{ number: 1, document_id: ID, filename: 'Hotels.pdf', location: null }] },
        ],
      }),
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    fireEvent.click(await screen.findByRole('button', { name: /^Travel budget/ }))

    expect(await screen.findByText('What is the travel budget?')).toBeInTheDocument()
    expect(screen.getByText(/This answer is hidden because a document it used is no longer available/)).toBeInTheDocument()
    expect(screen.getByText('Hotels up to 150 euros [1].')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '[1] Hotels.pdf' })).toBeInTheDocument()
  })

  it('deletes a conversation only after confirmation', async () => {
    let listed = [{ id: CONVERSATION, title: 'Travel budget', updated_at: '2026-10-26T09:00:00Z' }]
    const fetchMock = backend({
      ...available,
      'GET /api/ai/conversations': () => json(200, listed),
      [`DELETE /api/ai/conversations/${CONVERSATION}`]: () => {
        listed = []
        return { status: 204, ok: true, headers: new Headers(), json: async () => null }
      },
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    fireEvent.click(await screen.findByRole('button', { name: 'Delete conversation Travel budget' }))
    expect(calls(fetchMock).some(([, i]) => i.method === 'DELETE')).toBe(false)
    fireEvent.click(screen.getByRole('button', { name: 'Confirm delete' }))

    expect(await screen.findByText('Your conversations will appear here.')).toBeInTheDocument()
    expect(calls(fetchMock).filter(([, i]) => i.method === 'DELETE')).toHaveLength(1)
  })

  it('starts a new conversation when the current one no longer exists', async () => {
    let first = true
    const fetchMock = backend({
      ...available,
      'POST /api/ai/ask': () => {
        if (first) { first = false; return json(200, grounded) }
        return json(404, { detail: 'Conversation not found' })
      },
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('What is the travel budget?')
    await screen.findByText('The travel budget is 5000 euros [1].')
    await ask('And in dollars?')

    expect(await screen.findByRole('alert')).toHaveTextContent('This conversation no longer exists')
    first = true
    await ask('Again?')
    await vi.waitFor(() => expect(calls(fetchMock).filter(([, i]) => i.method === 'POST')).toHaveLength(3))
    const third = calls(fetchMock).filter(([, i]) => i.method === 'POST')[2]
    expect(JSON.parse(third[1].body as string)).toEqual({ question: 'Again?' })
  })

  it('rejects a conversation list with a malformed entry', async () => {
    backend({ ...available, 'GET /api/ai/conversations': () => json(200, [{ id: 'not-an-id', title: 'x', updated_at: 'now' }]) })

    renderSignedIn(<Chat />, { user: EMPLOYEE })

    expect(await screen.findByText('Your conversations could not be loaded.')).toBeInTheDocument()
  })

  // message routing (docs/decisions/0026)

  it('labels a general answer as not coming from the documents and shows no sources', async () => {
    backend({
      ...available,
      'POST /api/ai/ask': () => json(200, { conversation_id: CONVERSATION, answer: '¡Hola! ¿En qué puedo ayudarte?', grounded: false, sources: [], mode: 'general' }),
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('Hola')

    expect(await screen.findByText('¡Hola! ¿En qué puedo ayudarte?')).toBeInTheDocument()
    expect(screen.getByText('General answer · not from your documents')).toBeInTheDocument()
    expect(screen.queryByText('Sources')).not.toBeInTheDocument()
  })

  it('does not label a document answer as general', async () => {
    backend({ ...available, 'POST /api/ai/ask': () => json(200, grounded) })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('What is the travel budget?')

    await screen.findByText('The travel budget is 5000 euros [1].')
    expect(screen.queryByText('General answer · not from your documents')).not.toBeInTheDocument()
  })

  it.each([
    ['a general answer that claims to be grounded', { ...grounded, sources: [], mode: 'general' }],
    ['a general answer with sources', { ...grounded, grounded: false, mode: 'general' }],
    ['an answer without a mode', { conversation_id: CONVERSATION, answer: 'x', grounded: false, sources: [] }],
    ['an unknown mode', { conversation_id: CONVERSATION, answer: 'x', grounded: false, sources: [], mode: 'web' }],
  ])('rejects %s', async (_case, body) => {
    backend({ ...available, 'POST /api/ai/ask': () => json(200, body) })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('Hola')

    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong')
  })

  it('keeps the general label when a conversation is reopened', async () => {
    backend({
      ...available,
      'GET /api/ai/conversations': () => json(200, [{ id: CONVERSATION, title: 'Hola', updated_at: '2026-10-26T09:00:00Z' }]),
      [`GET /api/ai/conversations/${CONVERSATION}`]: () => json(200, {
        id: CONVERSATION, title: 'Hola',
        messages: [
          { speaker: 'user', text: 'Hola', hidden: false, grounded: null, sources: [], mode: null },
          { speaker: 'assistant', text: '¡Hola!', hidden: false, grounded: false, sources: [], mode: 'general' },
        ],
      }),
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    fireEvent.click(await screen.findByRole('button', { name: /^Hola/ }))

    expect(await screen.findByText('¡Hola!')).toBeInTheDocument()
    expect(screen.getByText('General answer · not from your documents')).toBeInTheDocument()
  })

  it('explains that general answers are marked as not coming from the documents', async () => {
    backend(available)

    renderSignedIn(<Chat />, { user: EMPLOYEE })

    expect(await screen.findByText(/General questions get a general answer, marked/)).toBeInTheDocument()
  })
})
