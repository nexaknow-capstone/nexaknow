import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { UploadForm } from './UploadForm'
import type { User } from '../auth/context'
import { MANAGER, backendDocument, renderSignedIn, respondWith } from '../screens/testSupport'

const ADMIN: User = { ...MANAGER, name: 'Alex Chen', role: 'super_admin', department: 'it' }
const MB = 1024 * 1024

function pdf(name = 'Q3 Budget.pdf', size?: number) {
  const file = new File(['%PDF-1.7 synthetic'], name, { type: 'application/pdf' })
  if (size !== undefined) Object.defineProperty(file, 'size', { value: size })
  return file
}

function renderForm(user: User = ADMIN) {
  const onUploaded = vi.fn()
  const auth = renderSignedIn(<UploadForm onUploaded={onUploaded} />, { user })
  return { onUploaded, auth }
}

function choose(file: File) {
  fireEvent.change(screen.getByLabelText('File'), { target: { files: [file] } })
}

function submit() {
  fireEvent.click(screen.getByRole('button', { name: 'Upload' }))
}

function sentForm(fetchMock: ReturnType<typeof respondWith>) {
  return (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].body as FormData
}

function sentRules(fetchMock: ReturnType<typeof respondWith>) {
  return JSON.parse(sentForm(fetchMock).get('access_rules') as string)
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('UploadForm', () => {
  it('offers only the file types the backend accepts', () => {
    renderForm()

    expect(screen.getByLabelText('File')).toHaveAttribute('accept', '.pdf,.txt,.csv,.docx,.xlsx,.pptx')
  })

  it('uploads with no rules unless the uploader adds them, and reports the result', async () => {
    const fetchMock = respondWith({ status: 201, body: backendDocument({ status: 'approved' }) })
    const { onUploaded } = renderForm()

    choose(pdf())
    submit()

    expect(await screen.findByRole('status')).toHaveTextContent('Uploaded “Q3 Budget.pdf”: Approved.')
    const form = sentForm(fetchMock)
    expect(form.get('owning_department')).toBe('it')
    expect(form.get('access_rules')).toBe('[]')
    expect(onUploaded).toHaveBeenCalledWith(expect.objectContaining({ status: 'approved' }))
    expect(screen.getByLabelText('File')).toHaveValue('')
  })

  it('normalizes department ids and sends a Super Admin\'s explicit rules', async () => {
    const fetchMock = respondWith({ status: 201, body: backendDocument() })
    renderForm()

    choose(pdf())
    fireEvent.change(screen.getByLabelText('Owning department'), { target: { value: '  Finance ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add access rule' }))
    fireEvent.change(screen.getByLabelText('Rule 1 department'), { target: { value: ' HR ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add access rule' }))
    fireEvent.change(screen.getByLabelText('Rule 2 effect'), { target: { value: 'deny' } })
    fireEvent.change(screen.getByLabelText('Rule 2 applies to'), { target: { value: 'role' } })
    fireEvent.change(screen.getByLabelText('Rule 2 role'), { target: { value: 'manager' } })
    submit()

    await screen.findByRole('status')
    expect(sentForm(fetchMock).get('owning_department')).toBe('finance')
    expect(sentRules(fetchMock)).toEqual([
      { effect: 'allow', subject_type: 'department', subject_value: 'hr' },
      { effect: 'deny', subject_type: 'role', subject_value: 'manager' },
    ])
  })

  // any case and any new department are accepted; what is sent is the id the
  // backend would store (docs/decisions/0034), with no fixed list
  it('accepts any case and new departments, sending the canonical id', async () => {
    const fetchMock = respondWith({ status: 201, body: backendDocument() })
    renderForm()

    expect(screen.queryByText(/Lowercase department id/)).not.toBeInTheDocument()
    expect(screen.getByLabelText('Owning department')).not.toHaveAttribute('aria-describedby')
    choose(pdf())
    fireEvent.change(screen.getByLabelText('Owning department'), { target: { value: 'Customer_Support' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add access rule' }))
    fireEvent.change(screen.getByLabelText('Rule 1 department'), { target: { value: 'FINANCE' } })
    submit()

    await screen.findByRole('status')
    expect(sentForm(fetchMock).get('owning_department')).toBe('customer_support')
    expect(sentRules(fetchMock)).toEqual([
      { effect: 'allow', subject_type: 'department', subject_value: 'finance' },
    ])
  })

  it('lets the uploader remove a rule before sending', async () => {
    const fetchMock = respondWith({ status: 201, body: backendDocument() })
    renderForm()

    choose(pdf())
    fireEvent.click(screen.getByRole('button', { name: 'Add access rule' }))
    fireEvent.click(screen.getByRole('button', { name: 'Remove rule 1' }))
    submit()

    await screen.findByRole('status')
    expect(sentRules(fetchMock)).toEqual([])
  })

  // the backend allows a Manager only their own department and its rules
  it('limits a Manager to their own department and department rules', async () => {
    const fetchMock = respondWith({ status: 201, body: backendDocument() })
    renderForm(MANAGER)

    expect(screen.getByLabelText('Owning department')).toHaveAttribute('readonly')
    // the department label is shown; the stored id is what is sent below
    expect(screen.getByLabelText('Owning department')).toHaveValue('Finance')
    expect(screen.getByText('Managers upload into their own department.')).toBeInTheDocument()
    expect(screen.getByText(/A Super Admin reviews your upload/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Add access rule' }))
    expect(screen.getByText('Finance', { selector: 'span' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Rule 1 applies to')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Rule 1 department')).not.toBeInTheDocument()

    choose(pdf())
    submit()

    await screen.findByRole('status')
    expect(sentForm(fetchMock).get('owning_department')).toBe('finance')
    expect(sentRules(fetchMock)).toEqual([
      { effect: 'allow', subject_type: 'department', subject_value: 'finance' },
    ])
  })

  it.each([
    ['no file', null, 'Choose a file to upload.'],
    ['an unsupported type', pdf('notes.doc'), 'Choose a PDF, TXT, CSV, DOCX, XLSX or PPTX file.'],
    ['an empty file', pdf('empty.pdf', 0), 'The file is empty.'],
    ['a file over 25 MB', pdf('big.pdf', 25 * MB + 1), 'The file is larger than 25 MB.'],
  ])('sends nothing for %s', (_case, file, message) => {
    const fetchMock = respondWith({ status: 201, body: backendDocument() })
    renderForm()

    if (file) choose(file)
    submit()

    expect(screen.getByRole('alert')).toHaveTextContent(message)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('accepts a file of exactly 25 MB', async () => {
    const fetchMock = respondWith({ status: 201, body: backendDocument() })
    renderForm()

    choose(pdf('limit.pdf', 25 * MB))
    submit()

    await screen.findByRole('status')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('sends nothing without an owning department or with an empty rule', () => {
    const fetchMock = respondWith({ status: 201, body: backendDocument() })
    renderForm()

    choose(pdf())
    fireEvent.change(screen.getByLabelText('Owning department'), { target: { value: '   ' } })
    submit()
    expect(screen.getByRole('alert')).toHaveTextContent('Enter the department that owns the document.')

    fireEvent.change(screen.getByLabelText('Owning department'), { target: { value: 'it' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add access rule' }))
    fireEvent.change(screen.getByLabelText('Rule 1 department'), { target: { value: ' ' } })
    submit()
    expect(screen.getByRole('alert')).toHaveTextContent('Complete or remove each access rule.')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('shows that it is uploading and cannot be sent twice', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    renderForm()

    choose(pdf())
    submit()

    return vi.waitFor(() => {
      expect(screen.getByRole('button', { name: 'Uploading…' })).toBeDisabled()
    })
  })

  it.each([
    [422, 'File was blocked by malware scanning', 'The antivirus blocked this file. It was not stored.'],
    [503, 'File could not be scanned. Try again later.', 'The antivirus could not check the file right now.'],
    [503, 'Uploads are not available', 'Uploads are not available right now.'],
    [422, 'Unsupported file type', 'Choose a PDF, TXT, CSV, DOCX, XLSX or PPTX file.'],
    [422, 'Not a valid PDF', 'The file is not a valid PDF.'],
    [422, 'Invalid access rules', 'One of the access rules is not valid.'],
    [413, 'File exceeds the maximum upload size', 'The file is larger than 25 MB.'],
    [403, 'Upload not allowed', 'You are not allowed to upload into this department or with these access rules.'],
  ])('explains a %i "%s" from the backend', async (status, detail, message) => {
    respondWith({ status, body: { detail } })
    renderForm()

    choose(pdf())
    submit()

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
  })

  // only known backend messages are translated; nothing else is shown
  it('never shows an unknown backend message', async () => {
    respondWith({ status: 422, body: { detail: 'psycopg.errors.UndefinedColumn at /srv/app' } })
    renderForm()

    choose(pdf())
    submit()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('The upload failed. Check the documents list before trying again.')
    expect(alert).not.toHaveTextContent('psycopg')
  })

  it('reports a network failure without claiming nothing was stored', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    renderForm()

    choose(pdf())
    submit()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Could not reach the server. Check the documents list before trying again.'
    )
  })

  it('asks to sign in again when the session has expired', async () => {
    respondWith({ status: 401, body: { detail: 'Not authenticated' } })
    const { auth } = renderForm()

    choose(pdf())
    submit()
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in again' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Your session has expired.')
    expect(auth.signOut).toHaveBeenCalled()
  })

  it('shows the chosen file and announces it to screen readers', () => {
    renderForm()

    choose(pdf('Q3 Budget.pdf', 2 * MB))

    expect(screen.getByText('Q3 Budget.pdf')).toBeInTheDocument()
    expect(screen.getByText('2.0 MB · PDF')).toBeInTheDocument()
    expect(screen.getByText('Selected Q3 Budget.pdf, 2.0 MB.')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('explains an invalid file as soon as it is chosen', () => {
    renderForm()

    choose(pdf('notes.doc'))

    expect(screen.getByRole('alert')).toHaveTextContent('Choose a PDF, TXT, CSV, DOCX, XLSX or PPTX file.')
    expect(screen.getByLabelText('File')).toHaveAttribute('aria-invalid', 'true')
  })

  it('lets the uploader remove the chosen file', () => {
    const fetchMock = respondWith({ status: 201, body: backendDocument() })
    renderForm()

    choose(pdf())
    fireEvent.click(screen.getByRole('button', { name: 'Remove selected file' }))

    expect(screen.queryByText('Q3 Budget.pdf')).not.toBeInTheDocument()
    expect(screen.getByLabelText('File')).toHaveValue('')
    submit()
    expect(screen.getByRole('alert')).toHaveTextContent('Choose a file to upload.')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('uploads a file dropped on the dropzone', async () => {
    const fetchMock = respondWith({ status: 201, body: backendDocument() })
    renderForm()
    const dropzone = screen.getByText(/Drag a file here/).closest('label') as HTMLElement

    fireEvent.dragEnter(dropzone, { dataTransfer: { files: [] } })
    expect(screen.getByText('Drop the file to select it')).toBeInTheDocument()
    fireEvent.drop(dropzone, { dataTransfer: { files: [pdf('Dropped.pdf')] } })
    expect(screen.getByText('Dropped.pdf')).toBeInTheDocument()
    submit()

    await screen.findByRole('status')
    expect((sentForm(fetchMock).get('file') as File).name).toBe('Dropped.pdf')
  })

  it('accepts only one dropped file at a time', () => {
    renderForm()
    const dropzone = screen.getByText(/Drag a file here/).closest('label') as HTMLElement

    fireEvent.drop(dropzone, { dataTransfer: { files: [pdf('a.pdf'), pdf('b.pdf')] } })

    expect(screen.getByRole('alert')).toHaveTextContent('Drop one file at a time.')
    expect(screen.queryByText('a.pdf')).not.toBeInTheDocument()
  })

  it('never offers sensitivity levels', () => {
    renderForm()

    expect(screen.queryByText(/sensitivity|confidential|internal|general/i)).not.toBeInTheDocument()
  })
})
