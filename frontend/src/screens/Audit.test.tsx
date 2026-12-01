import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen, within } from '@testing-library/react'
import { Audit } from './Audit'
import { SUPER_ADMIN, backendDocument, renderSignedIn } from './testSupport'

function stored(overrides: Record<string, unknown> = {}) {
  return {
    id: '3f2b8c1e-5d4a-4b6c-8e7f-9a0b1c2d3e4f',
    occurred_at: '2026-10-22T09:02:00Z',
    actor_id: 'user_2abcDEF',
    action: 'document.approve',
    outcome: 'success',
    target_id: '6eaf0a18-7d4d-42ed-8228-3fad93da169d',
    department: null,
    ...overrides,
  }
}

// GET /identity/users as the backend sends it: names for display only
function person(id: string, name: string | null, department: string) {
  return { id, role: 'employee', department, job_title: null, active: true, name, email: null }
}

type Reply = { status: number; body?: unknown; headers?: Record<string, string> }
type Lists = { people?: Reply; documents?: Reply; deleted?: Reply; report?: Reply | (() => Promise<Reply>) }

const EMPTY: Reply = { status: 200, body: [] }

// the audit log's answers in order, as respondWith does; the lists that name
// actors and targets (users, documents, deleted documents) are answered
// separately, empty by default, whenever the screen asks for them
function respondAudit(...responses: Reply[]) {
  return respondAuditWith({}, ...responses)
}

function respondAuditWith(lists: Lists, ...responses: Reply[]) {
  const queue = [...responses]
  const fetchMock = vi.fn(async (url?: string) => {
    const exporting = url === '/api/audit/events/export'
    const report = exporting && typeof lists.report === 'function' ? await lists.report() : lists.report
    const { status, body, headers } = exporting
      ? (report as Reply | undefined) ?? EMPTY
      : url?.startsWith('/api/identity/users')
        ? lists.people ?? EMPTY
        : url === '/api/documents/deleted'
          ? lists.deleted ?? EMPTY
          : url === '/api/documents'
            ? lists.documents ?? EMPTY
            : queue.length > 1 ? queue.shift()! : queue[0]
    return {
      status,
      ok: status >= 200 && status < 300,
      headers: new Headers(headers ?? { 'Content-Type': 'application/json' }),
      json: async () => body,
      blob: async () => new Blob([String(body ?? '')]),
    }
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const denied = stored({
  id: '9a1b2c3d-4e5f-4a6b-8c7d-0e1f2a3b4c5d',
  occurred_at: '2026-10-22T09:05:00Z',
  actor_id: 'user_2employee',
  action: 'audit.read',
  outcome: 'denied',
  target_id: null,
})

// the audit log requests only, in order (reports are counted separately)
function urls(fetchMock: ReturnType<typeof respondAudit>) {
  return (fetchMock.mock.calls as unknown as [string][])
    .map(([url]) => url)
    .filter((url) => url.startsWith('/api/audit/events') && url !== '/api/audit/events/export')
}

// the report requests: their JSON bodies, in order
function reportRequests(fetchMock: ReturnType<typeof respondAudit>) {
  return (fetchMock.mock.calls as unknown as [string, RequestInit][])
    .filter(([url]) => url === '/api/audit/events/export')
    .map(([, init]) => ({ method: init.method, body: JSON.parse(init.body as string) }))
}

const REPORT_FILE: Reply = {
  status: 200,
  body: 'Recorded (UTC),Actor\r\n',
  headers: {
    'Content-Type': 'text/csv; charset=utf-8',
    'Content-Disposition': 'attachment; filename="nexaknow-audit-report-20261130-1805.csv"',
    'X-Report-Events': '142',
  },
}

// the browser download: the file is handed to a link that is clicked
function captureDownloads() {
  const saved: string[] = []
  const original = { create: URL.createObjectURL, revoke: URL.revokeObjectURL }
  URL.createObjectURL = vi.fn(() => 'blob:report')
  URL.revokeObjectURL = vi.fn()
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    saved.push(this.download)
  })
  return {
    saved,
    restore: () => {
      click.mockRestore()
      URL.createObjectURL = original.create
      URL.revokeObjectURL = original.revoke
    },
  }
}

// what a row shows, column by column (When, Actor, Department, Action,
// Outcome, Target); the details column is checked separately
function shown(row: HTMLElement) {
  return within(row).getAllByRole('cell').slice(1, 6).map((cell) => cell.textContent)
}

const DOC_ID = '6eaf0a18-7d4d-42ed-8228-3fad93da169d'

// everything the interface can show a person: all text, including closed
// details, and the attributes that become tooltips or spoken labels.
// Values of form controls are not shown and are not included
function everythingShown(): string {
  const attributes = [...document.body.querySelectorAll('[title], [aria-label], [placeholder]')].flatMap(
    (el) => ['title', 'aria-label', 'placeholder'].map((name) => el.getAttribute(name) ?? '')
  )
  return [document.body.textContent ?? '', ...attributes].join('\n')
}

function expectNothingShown(...values: string[]) {
  const shownText = everythingShown()
  for (const value of values) expect(shownText).not.toContain(value)
}
const deletedDocument = (overrides: Record<string, unknown> = {}) => backendDocument({
  status: 'approved', deleted_at: '2026-11-20T09:00:00Z', deletion_source: 'direct',
  purge_after: '2026-12-20T09:00:00Z', purge_state: 'scheduled', purge_requested_at: null,
  purge_attempts: 0, last_purge_attempt_at: null, last_purge_error: null,
  next_purge_run_at: '2026-11-21T15:00:00Z', ...overrides,
})

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

// the screen renders up to 200 rows and reads three lists besides the
// events; alone each test takes about a second, but the first render in a
// busy worker can pass the default 5 s when the whole suite runs in parallel
describe('Audit screen', { timeout: 15_000 }, () => {
  it('shows a loading state, then the real events as stored', async () => {
    respondAudit({ status: 200, body: [denied, stored()] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(screen.getByText('Loading audit log…')).toBeInTheDocument()
    const rows = await screen.findAllByRole('row')
    expect(rows).toHaveLength(3) // header + 2 events
    // readable values only: no ids or stored action names in the row
    expect(shown(rows[1])).toEqual(['Unknown user', 'Not recorded', 'Audit log read', 'Denied', '—'])
    expect(rows[1].querySelector('time')).toHaveAttribute('dateTime', '2026-10-22T09:05:00Z')
    expect(shown(rows[2])).toEqual([
      'Unknown user', 'Not recorded', 'Document approved', 'Success', 'Document no longer available',
    ])
    expect(within(rows[2]).getByText('Details')).toBeVisible()
    // no actor id, target id or stored action name anywhere, details included
    expectNothingShown('user_2abcDEF', 'user_2employee', DOC_ID, 'document.approve', 'audit.read')
  })

  it('shows only the event id, recorded time, action and department in a row’s details', async () => {
    respondAudit({ status: 200, body: [stored({ department: 'customer_support' })] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })
    const row = (await screen.findAllByRole('row'))[1]
    fireEvent.click(within(row).getByText('Details'))
    // the details list is rendered once the disclosure has opened
    await within(row).findByText('Event ID')

    const details = row.querySelector('details')!
    const terms = [...details.querySelectorAll('dt')].map((dt) => dt.textContent)
    const values = [...details.querySelectorAll('dd')].map((dd) => dd.textContent)
    expect(terms).toEqual(['Event ID', 'Recorded (UTC)', 'Action', 'Department'])
    expect(values).toEqual([
      '3f2b8c1e-5d4a-4b6c-8e7f-9a0b1c2d3e4f', '2026-10-22T09:02:00Z', 'Document approved', 'Customer Support',
    ])
    expect(within(details).getByText('3f2b8c1e-5d4a-4b6c-8e7f-9a0b1c2d3e4f')).toBeVisible()
    expectNothingShown('user_2abcDEF', DOC_ID, 'document.approve', 'customer_support')
  })

  // nothing the backend does not store is shown or invented
  it('shows no names, emails, roles at the time or invented details', async () => {
    respondAudit({ status: 200, body: [stored()] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })
    await screen.findAllByRole('row')

    expect(screen.queryByText(/Alex Chen|Sam Okafor|Priya Nair|@nexaknow/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Role at time/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /View/ })).not.toBeInTheDocument()
  })

  // an action recorded by a newer backend still reads as words, never as its
  // stored name
  it('shows an action it has no label for as words', async () => {
    respondAudit({ status: 200, body: [stored({ action: 'document.archive_old_version' })] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const row = (await screen.findAllByRole('row'))[1]
    expect(shown(row)[2]).toBe('Document archive old version')
    expectNothingShown('document.archive_old_version')
  })

  // a purge that will be retried is recorded as failed (docs/decisions/0020)
  it('shows failed outcomes', async () => {
    respondAudit({ status: 200, body: [stored({ action: 'document.purge', outcome: 'failed' })] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const row = (await screen.findAllByRole('row'))[1]
    expect(shown(row).slice(2, 4)).toEqual(['Document permanently deleted', 'Failed'])
  })

  it('asks the backend again when a filter changes', async () => {
    const fetchMock = respondAudit(
      { status: 200, body: [denied, stored()] },
      { status: 200, body: [denied] },
      { status: 200, body: [denied] }
    )
    renderSignedIn(<Audit />, { user: SUPER_ADMIN })
    await screen.findAllByRole('row')

    fireEvent.change(screen.getByLabelText('Outcome'), { target: { value: 'denied' } })
    await vi.waitFor(() => expect(urls(fetchMock)).toHaveLength(2))
    fireEvent.change(screen.getByLabelText('Action'), { target: { value: 'audit.read' } })

    await vi.waitFor(() => {
      expect(urls(fetchMock)).toEqual([
        '/api/audit/events',
        '/api/audit/events?outcome=denied',
        '/api/audit/events?action=audit.read&outcome=denied',
      ])
    })
    expect(await screen.findAllByRole('row')).toHaveLength(2)
  })

  it('offers only the outcomes the backend records', async () => {
    respondAudit({ status: 200, body: [] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const options = within(screen.getByLabelText('Outcome')).getAllByRole('option')
    expect(options.map((o) => o.textContent)).toEqual(['All outcomes', 'Success', 'Denied', 'Failed'])
  })

  it('says when nothing has been recorded, and when filters match nothing', async () => {
    respondAudit({ status: 200, body: [] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByText('No events have been recorded yet.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Outcome'), { target: { value: 'denied' } })
    expect(await screen.findByText('No events match those filters.')).toBeInTheDocument()
  })

  it('says when only the newest 200 events are shown', async () => {
    const events = Array.from({ length: 200 }, (_, i) =>
      stored({ id: `3f2b8c1e-5d4a-4b6c-8e7f-${String(i).padStart(12, '0')}` })
    )
    respondAudit({ status: 200, body: events })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByText(/Showing the newest 200 events/)).toBeInTheDocument()
  })

  it('shows an error and no events when the backend fails, then retries', async () => {
    const fetchMock = respondAudit({ status: 500 }, { status: 200, body: [stored()] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the audit log.')
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Document approved')).toBeInTheDocument()
    expect(urls(fetchMock)).toHaveLength(2)
  })

  it('says access is denied on 403 and offers no retry', async () => {
    respondAudit({ status: 403, body: { detail: 'Audit access not allowed' } })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('You do not have access to the audit log.')
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })

  it('asks to sign in again on 401', async () => {
    respondAudit({ status: 401 })
    const auth = renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    fireEvent.click(await screen.findByRole('button', { name: 'Sign in again' }))

    expect(auth.signOut).toHaveBeenCalled()
  })

  it('shows an error for a malformed response rather than partial data', async () => {
    respondAudit({ status: 200, body: [stored(), stored({ outcome: 'maybe' })] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the audit log.')
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  // docs/decisions/0035: names from the user list, departments as recorded

  it('shows each actor by name only, and the department recorded with the event', async () => {
    respondAuditWith(
      { people: { status: 200, body: [person('user_2abcDEF', 'Alex Reyes', 'it')] } },
      { status: 200, body: [stored({ department: 'it' }), stored({ id: denied.id, actor_id: 'system:retention' })] }
    )

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const rows = await screen.findAllByRole('row')
    await within(rows[1]).findByText('Alex Reyes')
    expect(shown(rows[1]).slice(0, 2)).toEqual(['Alex Reyes', 'IT'])
    expectNothingShown('user_2abcDEF', 'system:retention')
    // a system job is named as such; no department is invented
    expect(shown(rows[2]).slice(0, 2)).toEqual(['System', 'Not recorded'])
  })

  it('says a name is unavailable, never showing an id, when the user list cannot be read', async () => {
    respondAuditWith({ people: { status: 500 } }, { status: 200, body: [stored()] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const row = (await screen.findAllByRole('row'))[1]
    await vi.waitFor(() => expect(shown(row)[0]).toBe('Name unavailable'))
    expectNothingShown('user_2abcDEF')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('filters by person and by department in the backend query', async () => {
    const fetchMock = respondAuditWith(
      {
        people: {
          status: 200,
          body: [person('user_2abcDEF', 'Alex Reyes', 'it'), person('user_2priya', 'Priya Nair', 'finance')],
        },
      },
      { status: 200, body: [stored()] }
    )
    renderSignedIn(<Audit />, { user: SUPER_ADMIN })
    await screen.findByRole('option', { name: 'Priya Nair' })

    fireEvent.change(screen.getByLabelText('Person'), { target: { value: 'user_2priya' } })
    await vi.waitFor(() => expect(urls(fetchMock)).toHaveLength(2))
    fireEvent.change(screen.getByLabelText('Department'), { target: { value: 'finance' } })

    await vi.waitFor(() => {
      expect(urls(fetchMock)).toEqual([
        '/api/audit/events',
        '/api/audit/events?actor=user_2priya',
        '/api/audit/events?actor=user_2priya&department=finance',
      ])
    })
    const departments = within(screen.getByLabelText('Department')).getAllByRole('option')
    // labels shown, stored ids submitted (the request above sent department=finance)
    expect(departments.map((o) => [o.textContent, (o as HTMLOptionElement).value])).toEqual([
      ['All departments', ''], ['Finance', 'finance'], ['IT', 'it'],
    ])
    // people are listed by name; their ids are only option values
    expectNothingShown('user_2abcDEF', 'user_2priya')
    expect(screen.getByText(/never match a department/)).toBeInTheDocument()
  })

  it('sends a chosen period as from and to, in UTC', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 10, 30, 15, 0))
    try {
      const fetchMock = respondAudit({ status: 200, body: [] })
      renderSignedIn(<Audit />, { user: SUPER_ADMIN })
      await screen.findByText('No events have been recorded yet.')

      fireEvent.change(screen.getByLabelText('Period'), { target: { value: 'today' } })

      const from = new Date(2026, 10, 30).toISOString()
      const to = new Date(2026, 11, 1).toISOString()
      await vi.waitFor(() => {
        expect(urls(fetchMock)).toEqual([
          '/api/audit/events',
          `/api/audit/events?${new URLSearchParams({ from, to })}`,
        ])
      })
    } finally {
      vi.useRealTimers()
    }
  })

  it('includes the end day of custom dates, and refuses a reversed range without asking', async () => {
    const fetchMock = respondAudit({ status: 200, body: [] })
    renderSignedIn(<Audit />, { user: SUPER_ADMIN })
    await screen.findByText('No events have been recorded yet.')

    fireEvent.change(screen.getByLabelText('Period'), { target: { value: 'custom' } })
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2026-11-10' } })
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2026-11-12' } })

    const from = new Date(2026, 10, 10).toISOString()
    const to = new Date(2026, 10, 13).toISOString()
    await vi.waitFor(() => {
      expect(urls(fetchMock).at(-1)).toBe(`/api/audit/events?${new URLSearchParams({ from, to })}`)
    })
    const asked = urls(fetchMock).length

    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2026-11-20' } })

    expect(await screen.findByRole('alert')).toHaveTextContent('The start date must be on or before the end date.')
    expect(urls(fetchMock)).toHaveLength(asked)
  })

  // targets: named from the lists the Super Admin can read, never invented

  it('names a document target, including a deleted one, with one request per list', async () => {
    const deletedId = '7b1c2d3e-4f5a-4b6c-8d7e-9f0a1b2c3d4e'
    const fetchMock = respondAuditWith(
      {
        documents: { status: 200, body: [backendDocument({ filename: 'Q3 Budget.pdf' })] },
        deleted: { status: 200, body: [deletedDocument({ id: deletedId, filename: 'Old Policy.pdf' })] },
      },
      {
        status: 200,
        body: [
          stored({ action: 'document.download' }),
          stored({ id: denied.id, action: 'document.restore', target_id: deletedId }),
          stored({ id: '1c2d3e4f-5a6b-4c7d-8e9f-0a1b2c3d4e5f', action: 'knowledge.reindex' }),
        ],
      }
    )

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const rows = await screen.findAllByRole('row')
    await vi.waitFor(() => expect(shown(rows[1])[4]).toBe('Q3 Budget.pdf'))
    expect(shown(rows[2])[4]).toBe('Old Policy.pdf (deleted)')
    expect(shown(rows[3])[4]).toBe('Q3 Budget.pdf')
    expectNothingShown(DOC_ID, '7b1c2d3e-4f5a-4b6c-8d7e-9f0a1b2c3d4e')
    const calls = (fetchMock.mock.calls as unknown as [string][]).map(([url]) => url)
    expect(calls.filter((u) => u === '/api/documents')).toHaveLength(1)
    expect(calls.filter((u) => u === '/api/documents/deleted')).toHaveLength(1)
  })

  it('says a permanently deleted document is no longer available', async () => {
    respondAudit({ status: 200, body: [stored({ action: 'document.purge' })] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const row = (await screen.findAllByRole('row'))[1]
    await vi.waitFor(() => expect(shown(row)[4]).toBe('Document no longer available'))
  })

  it('says a document name is unavailable when the document lists cannot be read', async () => {
    respondAuditWith({ documents: { status: 500 } }, { status: 200, body: [stored({ action: 'document.download' })] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const row = (await screen.findAllByRole('row'))[1]
    await vi.waitFor(() => expect(shown(row)[4]).toBe('A document (name unavailable)'))
  })

  it('describes targets that are not documents without guessing a name', async () => {
    respondAuditWith(
      { people: { status: 200, body: [person('user_2priya', 'Priya Nair', 'finance')] } },
      {
        status: 200,
        body: [
          stored({ action: 'user.access_change', target_id: 'user_2priya' }),
          stored({ id: denied.id, action: 'user.job_title_change', target_id: 'user_2gone' }),
          stored({ id: '1c2d3e4f-5a6b-4c7d-8e9f-0a1b2c3d4e5f', action: 'ai.conversation_delete' }),
          stored({ id: '2d3e4f5a-6b7c-4d8e-9f0a-1b2c3d4e5f6a', action: 'document.cancel_deletion_request', outcome: 'denied' }),
          stored({ id: '3e4f5a6b-7c8d-4e9f-8a1b-2c3d4e5f6a7b', action: 'document.archive' }),
        ],
      }
    )

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })

    const rows = await screen.findAllByRole('row')
    await vi.waitFor(() => expect(shown(rows[1])[4]).toBe('Priya Nair'))
    expect(shown(rows[2])[4]).toBe('A user no longer listed')
    expect(shown(rows[3])[4]).toBe('A conversation')
    expect(shown(rows[4])[4]).toBe('A deletion request')
    // an action this screen does not know reads as words, never its stored name
    expect(shown(rows[5]).slice(2)).toEqual(['Document archive', 'Success', 'Not shown here'])
    expectNothingShown('user_2priya', 'user_2gone', DOC_ID, 'document.archive', 'ai.conversation_delete')
  })

  // Generate Report (docs/decisions/0036): every event matching the active
  // filters, built and audited by the backend, downloaded as a file

  it('offers no report while nothing matches the filters', async () => {
    respondAudit({ status: 200, body: [] })

    renderSignedIn(<Audit />, { user: SUPER_ADMIN })
    await screen.findByText('No events have been recorded yet.')

    expect(screen.getByRole('button', { name: 'Generate Report' })).toBeDisabled()
  })

  it('generates a CSV of the active filters and downloads it', async () => {
    const fetchMock = respondAuditWith({ report: REPORT_FILE }, { status: 200, body: [stored()] })
    const downloads = captureDownloads()
    try {
      renderSignedIn(<Audit />, { user: SUPER_ADMIN })
      await screen.findAllByRole('row')
      fireEvent.change(screen.getByLabelText('Outcome'), { target: { value: 'denied' } })
      await vi.waitFor(() => expect(urls(fetchMock)).toHaveLength(2))
      await screen.findAllByRole('row')

      const trigger = screen.getByRole('button', { name: 'Generate Report' })
      expect(trigger).toHaveAttribute('aria-expanded', 'false')
      fireEvent.click(trigger)
      expect(trigger).toHaveAttribute('aria-expanded', 'true')
      const formats = within(screen.getByRole('group', { name: 'Report format' }))
      expect(formats.getAllByRole('button').map((b) => b.textContent)).toEqual(['CSV', 'Excel (.xlsx)'])
      fireEvent.click(formats.getByRole('button', { name: 'CSV' }))

      expect(await screen.findByRole('status')).toHaveTextContent('Report downloaded (142 events).')
      // a POST with the filters in its body, never in the URL
      expect(reportRequests(fetchMock)).toEqual([{ method: 'POST', body: { format: 'csv', outcome: 'denied' } }])
      expect(downloads.saved).toEqual(['nexaknow-audit-report-20261130-1805.csv'])
    } finally {
      downloads.restore()
    }
  })

  it('generates an Excel report with every active filter', async () => {
    const fetchMock = respondAuditWith(
      {
        people: { status: 200, body: [person('user_2priya', 'Priya Nair', 'finance')] },
        report: { ...REPORT_FILE, headers: { ...REPORT_FILE.headers, 'Content-Disposition': 'attachment; filename="nexaknow-audit-report-20261130-1805.xlsx"' } },
      },
      { status: 200, body: [stored()] }
    )
    const downloads = captureDownloads()
    try {
      renderSignedIn(<Audit />, { user: SUPER_ADMIN })
      await screen.findByRole('option', { name: 'Priya Nair' })
      fireEvent.change(screen.getByLabelText('Person'), { target: { value: 'user_2priya' } })
      fireEvent.change(screen.getByLabelText('Department'), { target: { value: 'finance' } })
      fireEvent.change(screen.getByLabelText('Action'), { target: { value: 'document.approve' } })
      await vi.waitFor(() => expect(urls(fetchMock)).toHaveLength(4))
      await screen.findAllByRole('row')

      fireEvent.click(screen.getByRole('button', { name: 'Generate Report' }))
      fireEvent.click(screen.getByRole('button', { name: 'Excel (.xlsx)' }))

      await screen.findByRole('status')
      expect(reportRequests(fetchMock)[0].body).toEqual({
        format: 'xlsx', action: 'document.approve', actor: 'user_2priya', department: 'finance',
      })
      expect(downloads.saved).toEqual(['nexaknow-audit-report-20261130-1805.xlsx'])
    } finally {
      downloads.restore()
    }
  })

  it('says it is generating, and allows no second report meanwhile', async () => {
    let finish: (reply: Reply) => void = () => {}
    const pending = new Promise<Reply>((resolve) => { finish = resolve })
    respondAuditWith({ report: () => pending }, { status: 200, body: [stored()] })
    const downloads = captureDownloads()
    try {
      renderSignedIn(<Audit />, { user: SUPER_ADMIN })
      await screen.findAllByRole('row')
      fireEvent.click(screen.getByRole('button', { name: 'Generate Report' }))
      fireEvent.click(screen.getByRole('button', { name: 'CSV' }))

      expect(await screen.findByRole('button', { name: 'Generating…' })).toBeDisabled()
      finish(REPORT_FILE)
      expect(await screen.findByRole('status')).toHaveTextContent('Report downloaded')
    } finally {
      downloads.restore()
    }
  })

  it.each([
    [{ status: 422, body: { detail: 'More than 10000 events match these filters. Narrow them to export a report.' } },
      'More than 10,000 events match these filters. Narrow them to generate a report.'],
    [{ status: 429, body: { detail: 'Report limit reached. Try again later.' } },
      'You have generated 10 reports in the last hour. Try again later.'],
    [{ status: 403, body: { detail: 'Audit access not allowed' } }, 'You do not have access to the audit log.'],
    [{ status: 401 }, 'Your session has expired. Sign in again to generate a report.'],
    [{ status: 500 }, 'The report could not be generated. Please try again.'],
  ])('explains a failed report (%#)', async (reply, message) => {
    respondAuditWith({ report: reply }, { status: 200, body: [stored()] })
    const downloads = captureDownloads()
    try {
      renderSignedIn(<Audit />, { user: SUPER_ADMIN })
      await screen.findAllByRole('row')
      fireEvent.click(screen.getByRole('button', { name: 'Generate Report' }))
      fireEvent.click(screen.getByRole('button', { name: 'CSV' }))

      expect(await screen.findByRole('alert')).toHaveTextContent(message)
      expect(downloads.saved).toEqual([])
    } finally {
      downloads.restore()
    }
  })

  it('clears the last report’s result when the filters change', async () => {
    const fetchMock = respondAuditWith({ report: REPORT_FILE }, { status: 200, body: [stored()] })
    const downloads = captureDownloads()
    try {
      renderSignedIn(<Audit />, { user: SUPER_ADMIN })
      await screen.findAllByRole('row')
      fireEvent.click(screen.getByRole('button', { name: 'Generate Report' }))
      fireEvent.click(screen.getByRole('button', { name: 'CSV' }))
      await screen.findByRole('status')

      fireEvent.change(screen.getByLabelText('Outcome'), { target: { value: 'failed' } })
      await vi.waitFor(() => expect(urls(fetchMock)).toHaveLength(2))

      expect(screen.queryByText(/Report downloaded/)).not.toBeInTheDocument()
    } finally {
      downloads.restore()
    }
  })
})
