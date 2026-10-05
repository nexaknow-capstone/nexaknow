export type Citation = {
  id: string
  document: string
  page: string
}

export type Answer = {
  text: string
  citations: Citation[]
  denied: boolean
  deniedReason?: string
}

export type Document = {
  id: string
  name: string
  department: string
  sensitivity: 'general' | 'internal' | 'confidential'
  /** Ingestion state. Only indexed documents can be retrieved in chat. */
  status: 'processing' | 'indexed' | 'failed'
  /** Whether this asker can open it. The backend decides; the UI only shows. */
  accessible: boolean
}

/** What the caller knows about the asker. The backend re-derives this from
 *  the session token — it is never trusted from the client. */
export type Asker = {
  role: string
  department: string
}

/** What the uploader supplies alongside the file. */
export type UploadRequest = {
  file: File
  department: string
  sensitivity: 'general' | 'internal' | 'confidential'
}

export type UploadResult = {
  id: string
  name: string
  /** Ingestion is asynchronous — the file is accepted before it is queryable. */
  status: 'processing' | 'indexed' | 'failed'
  message?: string
}

export type CopilotApi = {
  ask(question: string, asker: Asker): Promise<Answer>
  listDocuments(asker: Asker): Promise<Document[]>
  uploadDocument(request: UploadRequest, asker: Asker): Promise<UploadResult>
}
