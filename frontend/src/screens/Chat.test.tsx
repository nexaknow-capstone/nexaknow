import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { Chat } from './Chat'
import { EMPLOYEE, renderSignedIn } from './testSupport'

const ID = '6eaf0a18-7d4d-42ed-8228-3fad93da169d'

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

const available = { 'GET /api/ai/status': () => json(200, { configured: true }) }

async function ask(question: string) {
  fireEvent.change(await screen.findByLabelText('Ask a question about your documents'), { target: { value: question } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('Chat', () => {
  it('sends only the question and shows the grounded answer with its real sources', async () => {
    const fetchMock = backend({
      ...available,
      'POST /api/ai/ask': () => json(200, {
        answer: 'The travel budget is 5000 euros [1].', grounded: true,
        sources: [{ number: 1, document_id: ID, filename: 'Budget.pdf', location: 'page 2', excerpt: 'Travel budget: 5000' }],
      }),
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('What is the travel budget?')

    expect(await screen.findByText('The travel budget is 5000 euros [1].')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '[1] Budget.pdf' })).toBeInTheDocument()
    expect(screen.getByText('Travel budget: 5000')).toBeInTheDocument()
    const post = (fetchMock.mock.calls as unknown as [string, RequestInit][]).find(([, i]) => i.method === 'POST')!
    // the browser never sends role or department
    expect(JSON.parse(post[1].body as string)).toEqual({ question: 'What is the travel budget?' })
  })

  it('shows an honest refusal without sources', async () => {
    backend({
      ...available,
      'POST /api/ai/ask': () => json(200, { answer: 'I could not find enough information…', grounded: false, sources: [] }),
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('Peru leave policy?')

    expect(await screen.findByText('I could not find enough information…')).toBeInTheDocument()
    expect(screen.queryByText('Sources')).not.toBeInTheDocument()
  })

  it('says plainly when the Copilot is not configured, and offers no fake answers', async () => {
    backend({ 'GET /api/ai/status': () => json(200, { configured: false }) })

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
      'POST /api/ai/ask': () => json(200, { answer: 'x', grounded: false,
        sources: [{ number: 1, document_id: ID, filename: 'a.pdf', location: null, excerpt: 'y' }] }),
    })
    renderSignedIn(<Chat />, { user: EMPLOYEE })

    await ask('Anything?')

    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong')
  })
})
