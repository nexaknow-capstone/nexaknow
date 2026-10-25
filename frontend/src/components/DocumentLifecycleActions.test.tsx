import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { DocumentLifecycleActions } from './DocumentLifecycleActions'
import type { DocumentSummary } from '../api/documents'
import { EMPLOYEE, MANAGER, SUPER_ADMIN, renderSignedIn, respondWith } from '../screens/testSupport'

const ID = '6eaf0a18-7d4d-42ed-8228-3fad93da169d'
const DOC: DocumentSummary = {
  id: ID, filename: 'Q3.pdf', contentType: 'application/pdf', sizeBytes: 10,
  owningDepartment: 'finance', uploadedBy: 'user_m', uploadedAt: '2026-10-15T09:00:00Z',
  status: 'approved', reviewedBy: null, reviewedAt: null,
}
const BACKEND_DOC = {
  id: ID, filename: 'Q3.pdf', content_type: 'application/pdf', size_bytes: 10,
  owning_department: 'finance', uploaded_by: 'user_m', uploaded_at: '2026-10-15T09:00:00Z',
  status: 'approved', reviewed_by: null, reviewed_at: null,
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('DocumentLifecycleActions', () => {
  it('offers an Employee only the download', () => {
    renderSignedIn(<DocumentLifecycleActions document={DOC} onChanged={vi.fn()} />, { user: EMPLOYEE })

    expect(screen.getByRole('button', { name: 'Download' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Delete|Request deletion/ })).not.toBeInTheDocument()
  })

  it('lets a Super Admin delete only with a reason, and reports it after the backend answers', async () => {
    const fetchMock = respondWith({ status: 200, body: BACKEND_DOC })
    const onChanged = vi.fn()
    renderSignedIn(<DocumentLifecycleActions document={DOC} onChanged={onChanged} />, { user: SUPER_ADMIN })

    fireEvent.click(screen.getByRole('button', { name: 'Delete document' }))
    expect(screen.getByRole('button', { name: 'Confirm deletion' })).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Reason for deleting'), { target: { value: ' Outdated ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Confirm deletion' }))

    await vi.waitFor(() => expect(onChanged).toHaveBeenCalled())
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect([url, init.method, JSON.parse(init.body as string)]).toEqual([
      `/api/documents/${ID}`, 'DELETE', { reason: 'Outdated' },
    ])
  })

  it('lets a Manager of the owning department request deletion', async () => {
    const fetchMock = respondWith({
      status: 201,
      body: { id: '9a1b2c3d-4e5f-4a6b-8c7d-0e1f2a3b4c5d', document_id: ID, status: 'pending',
        requested_at: '2026-10-25T09:00:00Z', decided_at: null, reason: null, requested_by: null, filename: 'Q3.pdf' },
    })
    const onChanged = vi.fn()
    renderSignedIn(<DocumentLifecycleActions document={DOC} onChanged={onChanged} />, { user: MANAGER })

    fireEvent.click(screen.getByRole('button', { name: 'Request deletion' }))
    fireEvent.change(screen.getByLabelText('Reason for the request'), { target: { value: 'Replaced' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send request' }))

    await vi.waitFor(() => expect(onChanged).toHaveBeenCalledWith('Requested deletion of “Q3.pdf”.'))
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe(`/api/documents/${ID}/deletion-requests`)
  })

  it('offers no request to a Manager of another department', () => {
    renderSignedIn(
      <DocumentLifecycleActions document={{ ...DOC, owningDepartment: 'hr' }} onChanged={vi.fn()} />,
      { user: MANAGER }
    )

    expect(screen.queryByRole('button', { name: 'Request deletion' })).not.toBeInTheDocument()
  })

  it('offers the requesting Manager a cancel, and says the document stays available', () => {
    const pending = { id: '9a1b2c3d-4e5f-4a6b-8c7d-0e1f2a3b4c5d', requestedAt: '2026-10-25T09:00:00Z', mine: true }
    renderSignedIn(
      <DocumentLifecycleActions document={{ ...DOC, deletionRequest: pending }} onChanged={vi.fn()} />,
      { user: MANAGER }
    )

    expect(screen.getByRole('button', { name: 'Cancel deletion request' })).toBeInTheDocument()
    expect(screen.getByText(/stays\s+available until a Super Admin decides/)).toBeInTheDocument()
  })

  it('shows a safe message when the backend refuses', async () => {
    respondWith({ status: 429, body: { detail: 'Too many deletion requests. Try again later.' } })
    renderSignedIn(<DocumentLifecycleActions document={DOC} onChanged={vi.fn()} />, { user: MANAGER })

    fireEvent.click(screen.getByRole('button', { name: 'Request deletion' }))
    fireEvent.change(screen.getByLabelText('Reason for the request'), { target: { value: 'Replaced' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send request' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('several requests in a short time')
  })
})
