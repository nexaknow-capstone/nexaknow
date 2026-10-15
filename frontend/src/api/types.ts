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

export type Document = {
  id: string
  name: string
  department: string
  sensitivity: 'general' | 'internal' | 'confidential'
  status: 'processing' | 'indexed' | 'failed'
  uploadedBy?: string
  uploadedAt?: string
  /** How many Copilot answers have cited this document. Undefined until the
   *  backend can supply it. The UI shows "Not yet available" rather than 0,
   *  because zero citations and unknown are different facts. */
  citationCount?: number
  deletedBy?: string
  deletedAt?: string
  purgeAt?: string
}

export type Asker = {
  role: string
  department: string
  name?: string
}

export type UploadRequest = {
  file: File
  department: string
  sensitivity: 'general' | 'internal' | 'confidential'
}

export type UploadResult = {
  id: string
  name: string
  status: 'processing' | 'indexed' | 'failed'
  message?: string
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

export type CopilotApi = {
  ask(question: string, asker: Asker): Promise<Answer>
  listDocuments(asker: Asker): Promise<Document[]>
  listDeletedDocuments(asker: Asker): Promise<Document[]>
  uploadDocument(request: UploadRequest, asker: Asker): Promise<UploadResult>
  deleteDocument(id: string, asker: Asker): Promise<void>
  restoreDocument(id: string, asker: Asker): Promise<void>
  purgeDocument(id: string, asker: Asker): Promise<void>
  listAuditEvents(filter: AuditFilter, asker: Asker): Promise<AuditEvent[]>
}
