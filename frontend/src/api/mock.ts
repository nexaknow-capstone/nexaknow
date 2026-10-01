import type { Answer, Asker, CopilotApi } from './types'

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
      if (asker.role !== 'admin') {
        return {
          text: "You don't have access to any documents covering that topic.",
          citations: [],
          denied: true,
          deniedReason: 'Requires HR access',
        }
      }
    }

    return {
      text: 'The company handbook states that all staff complete security awareness training within 30 days of joining.',
      citations: [{ id: '1', document: 'Employee Handbook.pdf', page: 'p. 3' }],
      denied: false,
    }
  },
}