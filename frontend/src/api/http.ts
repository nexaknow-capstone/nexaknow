/**
 * Why a request to the backend failed. Screens decide what to show from this
 * (sign in again, no access, try again); they never fall back to mock data.
 *
 * - no-token: Clerk gave no session token, so no request was sent.
 * - http: the backend answered with a non-success status (see `status`).
 * - network: the request never got an answer (offline, backend down).
 * - invalid-response: a success status, but not the JSON we expected.
 */
export type ApiFailure = 'no-token' | 'http' | 'network' | 'invalid-response'

/**
 * The one error type for backend calls. The message is safe to show and never
 * contains the token or the response body; error bodies are not read at all.
 */
export class ApiError extends Error {
  readonly kind: ApiFailure
  /** The HTTP status when the backend answered, otherwise null. */
  readonly status: number | null

  constructor(kind: ApiFailure, status: number | null, message: string) {
    super(message)
    this.name = 'ApiError'
    this.kind = kind
    this.status = status
  }
}

/**
 * GET a backend endpoint as the signed-in user and return its JSON body.
 *
 * `path` is the backend path, e.g. '/documents'. The helper adds the /api
 * prefix: nginx (and the Vite dev proxy) strip it before forwarding, so the
 * backend receives /documents. Because the prefix is always added, the request
 * stays on our own origin and the token can never be sent anywhere else.
 *
 * The result is `unknown` on purpose: callers check its shape before using it,
 * rather than trusting a cast.
 */
export async function apiGet(
  path: string,
  getToken: () => Promise<string | null>
): Promise<unknown> {
  if (!path.startsWith('/')) {
    throw new Error(`API paths start with "/": ${path}`)
  }

  // A fresh token on every call: Clerk tokens are short-lived, and getToken
  // refreshes them. Without one we do not send an anonymous request.
  const token = await getToken()
  if (!token) {
    throw new ApiError('no-token', null, 'You are not signed in.')
  }

  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method: 'GET',
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
      // The backend sends Cache-Control: no-store; this keeps the browser from
      // answering from its cache with another moment's (or user's) data.
      cache: 'no-store',
    })
  } catch {
    throw new ApiError('network', null, 'Could not reach the server.')
  }

  if (!response.ok) {
    throw new ApiError('http', response.status, `Request failed (${response.status}).`)
  }

  // Every endpoint answers JSON. Anything else (for example the app's HTML
  // page when /api is not routed to the backend) is reported, not parsed.
  const contentType = response.headers.get('Content-Type') ?? ''
  if (!contentType.includes('application/json')) {
    throw new ApiError('invalid-response', response.status, 'Unexpected response from the server.')
  }
  try {
    return await response.json()
  } catch {
    throw new ApiError('invalid-response', response.status, 'Unexpected response from the server.')
  }
}
