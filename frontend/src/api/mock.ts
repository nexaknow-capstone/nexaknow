import type {
  Answer,
  Asker,
  CopilotApi,
  Document,
  UploadRequest,
  UploadResult,
} from './types'

/** Mirrors a real HTTP failure so the client layer handles it identically. */
export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** Retention before purge is TBD and will be configurable server-side.
 *  This value exists only so the mock can compute a date; the UI must not
 *  present it as policy. */
export const RETENTION_DAYS = 30

const SEEDED: Document[] = [
  { id: '1', name: 'Employee Handbook.pdf', department: 'All', sensitivity: 'general', status: 'indexed', uploadedBy: 'Alex Chen', uploadedAt: '2026-08-14T09:00:00+10:00' },
  { id: '2', name: 'Security Policy.pdf', department: 'All', sensitivity: 'general', status: 'indexed', uploadedBy: 'Alex Chen', uploadedAt: '2026-08-14T09:05:00+10:00' },
  { id: '3', name: 'Q3 Budget Report.pdf', department: 'Finance', sensitivity: 'confidential', status: 'indexed', uploadedBy: 'Priya Nair', uploadedAt: '2026-09-30T16:20:00+10:00' },
  { id: '4', name: 'Infrastructure Plan 2026.docx', department: 'IT', sensitivity: 'internal', status: 'indexed', uploadedBy: 'Alex Chen', uploadedAt: '2026-09-02T11:45:00+10:00' },
  { id: '5', name: 'Operations Runbook.pdf', department: 'Operations', sensitivity: 'internal', status: 'indexed', uploadedBy: 'Sam Okafor', uploadedAt: '2026-09-18T08:30:00+10:00' },
]

/** Session state only. The real store is Postgres. */
const store: Document[] = [...SEEDED]

function visible(d: Document, asker: Asker) {
  if (asker.role === 'super_admin') return true
  return d.sensitivity === 'general' || d.department === asker.department
}

function find(id: string, asker: Asker) {
  const doc = store.find((d) => d.id === id)
  if (!doc || !visible(doc, asker)) throw new ApiError(404, 'Not found')
  return doc
}

export const mockApi: CopilotApi = {
  async ask(question: string, asker: Asker): Promise<Answer> {
    await new Promise((r) => setTimeout(r, 800))
    const topic = question.toLowerCase()

    if (topic.includes('budget') || topic.includes('revenue')) {
      if (asker.department !== 'Finance' && asker.role !== 'super_admin') {
        throw new ApiError(403, 'Forbidden')
      }
      return {
        text: 'The Q3 infrastructure budget was allocated at $240,000, with 60% directed to cloud hosting and the remainder to tooling and licences.',
        citations: [
          { id: '1', document: 'Q3 Budget Report.pdf', page: 'p. 12' },
          { id: '2', document: 'Infrastructure Plan 2026.docx', page: 'p. 4' },
        ],
        denied: false,
      }
    }

    if (topic.includes('salary') || topic.includes('leave')) {
      if (asker.role !== 'super_admin') throw new ApiError(403, 'Forbidden')
    }

    return {
      text: 'The company handbook states that all staff complete security awareness training within 30 days of joining.',
      citations: [{ id: '1', document: 'Employee Handbook.pdf', page: 'p. 3' }],
      denied: false,
    }
  },

  async listDocuments(asker: Asker): Promise<Document[]> {
    await new Promise((r) => setTimeout(r, 400))
    return store.filter((d) => !d.deletedAt && visible(d, asker))
  },

  async listDeletedDocuments(asker: Asker): Promise<Document[]> {
    await new Promise((r) => setTimeout(r, 400))
    if (asker.role === 'employee') throw new ApiError(403, 'Forbidden')
    return store.filter((d) => d.deletedAt && visible(d, asker))
  },

  async uploadDocument(request: UploadRequest, asker: Asker): Promise<UploadResult> {
    await new Promise((r) => setTimeout(r, 1200))

    if (request.file.size > 10 * 1024 * 1024) {
      return { id: '', name: request.file.name, status: 'failed', message: 'File is larger than the 10 MB limit.' }
    }

    if (asker.role !== 'super_admin' && request.department !== asker.department) {
      return {
        id: '',
        name: request.file.name,
        status: 'failed',
        message: 'You can only upload documents to ' + asker.department + '.',
      }
    }

    const doc: Document = {
      id: crypto.randomUUID(),
      name: request.file.name,
      department: request.department,
      sensitivity: request.sensitivity,
      status: 'processing',
      uploadedBy: asker.name ?? 'Unknown',
      uploadedAt: new Date().toISOString(),
    }
    store.push(doc)
    setTimeout(() => { doc.status = 'indexed' }, 5000)

    return { id: doc.id, name: doc.name, status: 'processing', message: 'Uploaded. Indexing usually takes under a minute.' }
  },

  async deleteDocument(id: string, asker: Asker): Promise<void> {
    await new Promise((r) => setTimeout(r, 500))
    if (asker.role === 'employee') throw new ApiError(403, 'Forbidden')
    const doc = find(id, asker)
    const now = new Date()
    const purge = new Date(now)
    purge.setDate(purge.getDate() + RETENTION_DAYS)
    doc.deletedAt = now.toISOString()
    doc.deletedBy = asker.name ?? 'Unknown'
    doc.purgeAt = purge.toISOString()
  },

  async restoreDocument(id: string, asker: Asker): Promise<void> {
    await new Promise((r) => setTimeout(r, 500))
    if (asker.role === 'employee') throw new ApiError(403, 'Forbidden')
    const doc = find(id, asker)
    delete doc.deletedAt
    delete doc.deletedBy
    delete doc.purgeAt
  },

  async purgeDocument(id: string, asker: Asker): Promise<void> {
    await new Promise((r) => setTimeout(r, 500))
    if (asker.role !== 'super_admin') throw new ApiError(403, 'Forbidden')
    const i = store.findIndex((d) => d.id === id)
    if (i >= 0) store.splice(i, 1)
  },
}
