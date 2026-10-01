import type { Answer, CopilotApi } from './types'

/** Stand-in for the backend until SCRUM-6 lands. Shapes only, not real retrieval. */
export const mockApi: CopilotApi = {
  async ask(question: string): Promise<Answer> {
    // Simulate network latency so loading states are visible during development
    await new Promise((resolve) => setTimeout(resolve, 800))

    if (question.toLowerCase().includes('salary')) {
      return {
        text: "You don't have access to any documents covering that topic.",
        citations: [],
        denied: true,
        deniedReason: 'Requires HR access',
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
  },
}