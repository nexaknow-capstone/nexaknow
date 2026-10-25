import type { Answer, Asker, CopilotApi } from './types'

/** Mirrors a real HTTP failure so the client layer handles it identically. */
export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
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
}
