import type {
  Answer,
  AuditEvent,
  AuditFilter,
  Asker,
  CopilotApi,
} from './types'

/** Mirrors a real HTTP failure so the client layer handles it identically. */
export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}


/** Seeded audit trail. The backend is the real source; this mirrors its
 *  shape so the screen is ready to swap over. */
const AUDIT: AuditEvent[] = [
  { id: 'a1', timestamp: '2026-10-11T09:12:00+11:00', actorName: 'Sam Okafor', actorEmail: 'employee@nexaknow.demo', actorRole: 'employee', action: 'permission_denied', outcome: 'denied', target: 'Copilot query', detail: 'Query matched material outside the actor\'s access' },
  { id: 'a2', timestamp: '2026-10-11T09:10:00+11:00', actorName: 'Sam Okafor', actorEmail: 'employee@nexaknow.demo', actorRole: 'employee', action: 'query', outcome: 'success', target: 'Copilot query' },
  { id: 'a3', timestamp: '2026-10-11T08:55:00+11:00', actorName: 'Priya Nair', actorEmail: 'manager@nexaknow.demo', actorRole: 'manager', action: 'document_upload', outcome: 'success', target: 'Q4 Forecast.pdf', detail: 'Finance' },
  { id: 'a4', timestamp: '2026-10-11T08:40:00+11:00', actorName: 'Priya Nair', actorEmail: 'manager@nexaknow.demo', actorRole: 'manager', action: 'sign_in', outcome: 'success' },
  { id: 'a5', timestamp: '2026-10-10T17:20:00+11:00', actorName: 'Alex Chen', actorEmail: 'admin@nexaknow.demo', actorRole: 'super_admin', action: 'role_change', outcome: 'success', target: 'Sam Okafor', detail: 'employee to manager, then reverted' },
  { id: 'a6', timestamp: '2026-10-10T16:05:00+11:00', actorName: 'Alex Chen', actorEmail: 'admin@nexaknow.demo', actorRole: 'super_admin', action: 'document_delete', outcome: 'success', target: 'Operations Runbook.pdf' },
  { id: 'a7', timestamp: '2026-10-10T15:48:00+11:00', actorName: 'Sam Okafor', actorEmail: 'employee@nexaknow.demo', actorRole: 'employee', action: 'permission_denied', outcome: 'denied', target: 'Admin panel', detail: 'Attempted to open user management' },
]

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

  async listAuditEvents(filter: AuditFilter, asker: Asker): Promise<AuditEvent[]> {
    await new Promise((r) => setTimeout(r, 400))
    if (asker.role !== 'super_admin') throw new ApiError(403, 'Forbidden')

    return AUDIT.filter(
      (e) =>
        (!filter.outcome || e.outcome === filter.outcome) &&
        (!filter.action || e.action === filter.action)
    )
  },
}
