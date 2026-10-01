/** A source document backing an answer. */
export type Citation = {
  id: string
  document: string
  page: string
}

/**
 * The result of asking a question.
 * A denial is a normal outcome, not an error — permission rules working
 * correctly is expected behaviour in this system.
 */
export type Answer = {
  text: string
  citations: Citation[]
  denied: boolean
  deniedReason?: string
}

export type CopilotApi = {
  ask(question: string): Promise<Answer>
}