import type {
  Answer,
  Asker,
  CopilotApi,
  Document,
  UploadRequest,
  UploadResult,
} from './types'

/**
 * Stand-in for the backend until SCRUM-6 lands.
 *
 * Filtering here is illustrative only. In the real system, permission
 * filtering happens before retrieval in the backend — the frontend is never
 * the security boundary (AGENTS.md section 8).
 */

const SEEDED: Document[] = [
  { id: '1', name: 'Employee Handbook.pdf', department: 'All', sensitivity: 'general', status: 'indexed', accessible: true },
  { id: '2', name: 'Security Policy.pdf', department: 'All', sensitivity: 'general', status: 'indexed', accessible: true },
  { id: '3', name: 'Q3 Budget Report.pdf', department: 'Finance', sensitivity: 'confidential', status: 'indexed', accessible: true },
  { id: '4', name: 'Infrastructure Plan 2026.docx', department: 'IT', sensitivity: 'internal', status: 'indexed', accessible: true },
  { id: '5', name: 'Operations Runbook.pdf', department: 'Operations', sensitivity: 'internal', status: 'indexed', accessible: true },
]

/** Uploaded this session. Resets on reload — the real store is Postgres. */
const uploaded: Document[] = []

export const mockApi: CopilotApi = {
  async ask(question: string, asker: Asker): Promise<Answer> {
    await new Promise((resolve) => setTimeout(resolve, 800))
    const topic = question.toLowerCase()

    if (topic.includes('budget') || topic.includes('revenue')) {
      if (asker.department !== 'Finance') {
        return {
          text: "You don't have access to any documents covering that topic.",
          citations: [],
          denied: true,
          deniedReason: 'Requires Finance access',
        }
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
      return {
        text: "You don't have access to any documents covering that topic.",
        citations: [],
        denied: true,
        deniedReason: 'Requires HR access',
      }
    }

    return {
      text: 'The company handbook states that all staff complete security awareness training within 30 days of joining.',
      citations: [{ id: '1', document: 'Employee Handbook.pdf', page: 'p. 3' }],
      denied: false,
    }
  },

  async listDocuments(asker: Asker): Promise<Document[]> {
    await new Promise((resolve) => setTimeout(resolve, 400))
    return [...SEEDED, ...uploaded].filter(
      (d) => d.sensitivity === 'general' || d.department === asker.department
    )
  },

  async uploadDocument(
    request: UploadRequest,
    asker: Asker
  ): Promise<UploadResult> {
    await new Promise((resolve) => setTimeout(resolve, 1200))

    if (request.file.size > 10 * 1024 * 1024) {
      return { id: '', name: request.file.name, status: 'failed', message: 'File is larger than the 10 MB limit.' }
    }

    if (asker.role !== 'admin' && request.department !== asker.department) {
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
      accessible: true,
    }
    uploaded.push(doc)

    // Stands in for the ingestion pipeline: extract, chunk, embed.
    setTimeout(() => {
      doc.status = 'indexed'
    }, 5000)

    return {
      id: doc.id,
      name: doc.name,
      status: 'processing',
      message: 'Uploaded. Indexing usually takes under a minute.',
    }
  },
}
