# 0014. Frontend document API integration

- **Status:** Accepted; "error bodies are never read" superseded for
  uploads by 0016
- **Date:** 2026-10-19

## Context

`GET /documents` lists only the documents the caller may see, filtered by
the backend's access rules (0009) and lifecycle statuses (0010). The
frontend still used an in-browser mock with a different document model:
General / Internal / Confidential sensitivity labels, `processing` /
`indexed` / `failed` statuses, filtering by role and department in the
browser, and simulated upload, delete, recycle bin, restore and purge.
That model contradicted the backend contract, and AGENTS.md (Security
Invariants) does not allow the frontend to act as the security boundary.

## Decision

- **One way to call the backend:** `frontend/src/api/http.ts` (`apiGet`).
  It sends a fresh Clerk session token as `Authorization: Bearer` on every
  call (`getToken`, shared through the existing auth context), uses the
  relative `/api` prefix that Vite and nginx strip, sets
  `cache: 'no-store'`, sends nothing without a token, and reports
  failures as a typed `ApiError` (`no-token`, `http`, `network`,
  `invalid-response`) whose message never contains the token or the
  response body. No retries.
- **One document type:** `DocumentSummary` in
  `frontend/src/api/documents.ts`, mirroring the backend's
  `DocumentResponse` in camelCase. Responses are checked at runtime;
  only the known fields are kept, and only the backend's statuses
  (`pending_approval`, `approved`, `rejected`) are accepted.
- **The backend decides visibility.** The frontend sends no role or
  department to choose documents and never filters them itself.
- **No mock fallback.** If the API fails, the screen shows an error, never
  simulated or earlier data. The mock holds no documents.
- **Removed until real endpoints exist:** the sensitivity labels and the
  simulated upload, delete, recycle bin, restore and purge (deletion and
  versions are later slices, decisions 64–67; upload follows 0013).
- **Clerk ids are not names.** `uploadedBy` and `reviewedBy` hold Clerk
  user ids and are not displayed.

### Not the PII classification of decision 112

The removed labels were a document access setting from the prototype; in
this system access comes from explicit rules (0009), so the labels would
duplicate and contradict them. The specification's sensitive-data
handling (section 12, decision 112: PII detection, classification and
controls) classifies document content. It is a different, separate
requirement; this decision neither implements nor removes it.

## Consequences

- Documents and Dashboard show only real data. The Dashboard counts by the
  three real statuses.
- Chat and Audit still use the mock, which keeps its own `ApiError` until
  those screens move to the real API.
- A future upload form must send explicit access rules (0013).
- Pending, not decided here:
  - PII detection and classification (decision 112).
  - The department naming convention (departments are compared exactly).
  - Showing uploader and reviewer names instead of hiding Clerk ids.

## Alternatives considered

- **Keep a shared `Document` type alongside `DocumentSummary`:** two
  models of the same data, and the name collides with the browser's
  global `Document` type.
- **Keep sensitivity as a display label:** it would suggest a control the
  backend does not apply.
- **Fall back to mock data when the API fails:** it would present
  invented documents as real.
- **A global state manager to share the list between screens:** only one
  screen is shown at a time, so it adds complexity without a benefit.
