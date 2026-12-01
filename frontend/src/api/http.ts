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
 * contains the token or the response body.
 *
 * `detail` is the backend's `{"detail": "..."}` text, read only for requests
 * that ask for it (uploads, docs/decisions/0016) and never logged. Screens
 * must not show it directly: they translate known messages and fall back to
 * their own text for anything else.
 */
export class ApiError extends Error {
  readonly kind: ApiFailure
  /** The HTTP status when the backend answered, otherwise null. */
  readonly status: number | null
  readonly detail: string | null

  constructor(kind: ApiFailure, status: number | null, message: string, detail: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.kind = kind
    this.status = status
    this.detail = detail
  }
}

const MAX_DETAIL_LENGTH = 200

/**
 * GET a backend endpoint as the signed-in user and return its JSON body.
 *
 * `path` is the backend path, e.g. '/documents'. The helper adds the /api
 * prefix: nginx (and the Vite dev proxy) strip it before forwarding, so the
 * backend receives /documents. Because the prefix is always added, the request
 * stays on our own origin and the token can never be sent anywhere else.
 *
 * The result is `unknown` on purpose: callers check its shape before using it,
 * rather than trusting a cast. Error bodies are not read.
 */
export function apiGet(
  path: string,
  getToken: () => Promise<string | null>
): Promise<unknown> {
  return send(path, getToken, { method: 'GET' }, false)
}

/**
 * POST multipart form data (a file upload) as the signed-in user and return
 * the JSON body. The browser sets the multipart Content-Type and boundary.
 * On failure the backend's `detail` text is kept on the ApiError so the
 * caller can recognise known messages (for example a file blocked by the
 * malware scanner).
 */
export function apiPostForm(
  path: string,
  form: FormData,
  getToken: () => Promise<string | null>
): Promise<unknown> {
  return send(path, getToken, { method: 'POST', body: form }, true)
}

/**
 * POST with no body as the signed-in user (an action such as approving a
 * document) and return the JSON body. Like apiGet, error bodies are not read:
 * the status tells the caller what happened.
 */
export function apiPost(
  path: string,
  getToken: () => Promise<string | null>
): Promise<unknown> {
  return send(path, getToken, { method: 'POST' }, false)
}

/**
 * PUT a JSON body as the signed-in user and return the JSON answer. The
 * backend's `detail` text is kept on failure so the caller can translate its
 * known validation messages (docs/decisions/0018).
 */
export function apiPutJson(
  path: string,
  body: unknown,
  getToken: () => Promise<string | null>
): Promise<unknown> {
  return send(path, getToken, { method: 'PUT', body: JSON.stringify(body) }, true)
}

/**
 * POST a JSON body as the signed-in user and return the JSON answer, keeping
 * the backend's `detail` text on failure for the caller to translate.
 */
export function apiPostJson(
  path: string,
  body: unknown,
  getToken: () => Promise<string | null>
): Promise<unknown> {
  return send(path, getToken, { method: 'POST', body: JSON.stringify(body) }, true)
}

/** DELETE with a JSON body (for example a required reason). */
export function apiDeleteJson(
  path: string,
  body: unknown,
  getToken: () => Promise<string | null>
): Promise<unknown> {
  return send(path, getToken, { method: 'DELETE', body: JSON.stringify(body) }, true)
}

/**
 * DELETE without a body, for endpoints that answer 204 No Content (for
 * example deleting a conversation). Only the status matters; no body is read.
 */
export async function apiDelete(
  path: string,
  getToken: () => Promise<string | null>
): Promise<void> {
  const response = await authorizedFetch(path, getToken, { method: 'DELETE' }, 'application/json')
  if (!response.ok) {
    throw new ApiError('http', response.status, `Request failed (${response.status}).`)
  }
}

/**
 * GET a file as the signed-in user (a document download). The token is sent
 * in the Authorization header, never in a URL, so it cannot leak through
 * links or history. Returns the bytes and the server's content type.
 */
export async function apiGetBlob(
  path: string,
  getToken: () => Promise<string | null>
): Promise<Blob> {
  const response = await authorizedFetch(path, getToken, { method: 'GET' }, '*/*')
  if (!response.ok) {
    throw new ApiError('http', response.status, `Request failed (${response.status}).`)
  }
  return await response.blob()
}

/**
 * POST a JSON body and receive a file (a generated report), with the
 * response headers for the file's name and details. On failure the
 * backend's `detail` is kept for the caller to translate, as apiPostJson
 * does; it is never shown directly.
 */
export async function apiPostJsonBlob(
  path: string,
  body: unknown,
  getToken: () => Promise<string | null>
): Promise<{ blob: Blob; headers: Headers }> {
  const response = await authorizedFetch(path, getToken, { method: 'POST', body: JSON.stringify(body) }, '*/*')
  if (!response.ok) {
    const detail = await errorDetail(response)
    throw new ApiError('http', response.status, `Request failed (${response.status}).`, detail)
  }
  return { blob: await response.blob(), headers: response.headers }
}

async function authorizedFetch(
  path: string,
  getToken: () => Promise<string | null>,
  init: { method: 'GET' | 'POST' | 'PUT' | 'DELETE'; body?: FormData | string },
  accept: string
): Promise<Response> {
  if (!path.startsWith('/')) {
    throw new Error(`API paths start with "/": ${path}`)
  }
  const token = await getToken()
  if (!token) {
    throw new ApiError('no-token', null, 'You are not signed in.')
  }
  try {
    return await fetch(`/api${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: accept,
        ...(typeof init.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      },
      cache: 'no-store',
    })
  } catch {
    throw new ApiError('network', null, 'Could not reach the server.')
  }
}

async function send(
  path: string,
  getToken: () => Promise<string | null>,
  init: { method: 'GET' | 'POST' | 'PUT' | 'DELETE'; body?: FormData | string },
  readErrorDetail: boolean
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
      ...init,
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: 'application/json',
        // a string body is JSON; FormData sets its own multipart type
        ...(typeof init.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      },
      // The backend sends Cache-Control: no-store; this keeps the browser from
      // answering from its cache with another moment's (or user's) data.
      cache: 'no-store',
    })
  } catch {
    throw new ApiError('network', null, 'Could not reach the server.')
  }

  if (!response.ok) {
    const detail = readErrorDetail ? await errorDetail(response) : null
    throw new ApiError('http', response.status, `Request failed (${response.status}).`, detail)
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

// only a short string `detail` is kept; anything else (FastAPI's list of
// validation errors, HTML from a proxy, unreadable bodies) becomes null
async function errorDetail(response: Response): Promise<string | null> {
  try {
    const body: unknown = await response.json()
    if (typeof body === 'object' && body !== null && 'detail' in body) {
      const detail = (body as { detail: unknown }).detail
      if (typeof detail === 'string' && detail.length <= MAX_DETAIL_LENGTH) return detail
    }
  } catch {
    // not JSON: there is no detail to read
  }
  return null
}
