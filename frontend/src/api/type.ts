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

/** What the caller knows about the asker. The backend re-derives this from
 *  the session token — it is never trusted from the client. */
export type Asker = {
  role: string
  department: string
}

export type CopilotApi = {
  ask(question: string, asker: Asker): Promise<Answer>
}