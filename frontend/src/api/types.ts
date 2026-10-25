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

/** Contract of the mock that Chat still uses until its backend endpoint
 *  exists. Documents and Audit use the real API (./documents.ts, ./audit.ts). */
export type CopilotApi = {
  ask(question: string, asker: Asker): Promise<Answer>
}
