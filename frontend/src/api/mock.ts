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
 * The filtering here is illustrative only. In the real system, permission
 * filtering happens before retrieval in the backend — the frontend is never
 * the security boundary (AGENTS.md §8).
 */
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

    const all: Document[] = [
      { id: '1', name: 'Employee Handbook.pdf', department: 'All', sensitivity: 'general', accessible: true },
      { id: '2', name: 'Security Policy.pdf', department: 'All', sensitivity: 'general', accessible: true },
      { id: '3', name: 'Q3 Budget Report.pdf', department: 'Finance', sensitivity: 'confidential', accessible: true },
      { id: '4', name: 'Infrastructure Plan 2026.docx', department: 'IT', sensitivity: 'internal', accessible: true },
      { id: '5', name: 'Operations Runbook.pdf', department: 'Operations', sensitivity: 'internal', accessible: true },
    ]

    // Mirrors the backend rule: general is open to all; otherwise the asker's
    // department must match. Restricted documents are never sent to the client.
    return all.filter(
      (d) => d.sensitivity === 'general' || d.department === asker.department
    )
  },

  async uploadDocument(
    request: UploadRequest,
    asker: Asker
  ): Promise<UploadResult> {
    await new Promise((resolve) => setTimeout(resolve, 1200))

    if (request.file.size > 10 * 1024 * 1024) {
      return {
        id: '',
        name: request.file.name,
        status: 'failed',
        message: 'File is larger than the 10 MB limit.',
      }
    }

    // Managers cannot classify into a department they don't belong to —
    // otherwise they could inject content into a department they can't read.
    if (asker.role !== 'admin' && request.department !== asker.department) {
      return {
        id: '',
        name: request.file.name,
        status: 'failed',
        message: `You can only upload documents to ${asker.department}.`,
      }
    }

    return {
      id: crypto.randomUUID(),
      name: request.file.name,
      status: 'processing',
      message: 'Uploaded. Indexing usually takes under a minute.',
    }
  },
}