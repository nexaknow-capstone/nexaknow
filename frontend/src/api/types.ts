export type Citation = {
  id: string
  document: string
  page: string
}

export type Answer = {
  text: string
  citations: Citation[]
  denied: boolean
}

// Documents are not modelled here: their single frontend type is
// DocumentSummary in ./documents.ts, mirroring the real GET /documents.

export type Asker = {
  role: string
  department: string
  name?: string
}

/** An audited action. Mirrors the backend's audit module: actor, action,
 *  target where applicable, outcome and timestamp. */
export type AuditEvent = {
  id: string
  timestamp: string
  actorName: string
  actorEmail: string
  /** Role held at the time of the action, not the actor's role now. */
  actorRole: string
  action:
    | 'sign_in'
    | 'query'
    | 'document_view'
    | 'document_upload'
    | 'document_delete'
    | 'document_restore'
    | 'role_change'
    | 'permission_denied'
  target?: string
  outcome: 'success' | 'denied' | 'failed'
  /** Free-text context. Never includes document content. */
  detail?: string
}

export type AuditFilter = {
  outcome?: 'success' | 'denied' | 'failed'
  action?: AuditEvent['action']
}

/** Contract of the mock that Chat and Audit still use until their backend
 *  endpoints exist. Documents use the real API (./documents.ts) instead. */
export type CopilotApi = {
  ask(question: string, asker: Asker): Promise<Answer>
  listAuditEvents(filter: AuditFilter, asker: Asker): Promise<AuditEvent[]>
}
