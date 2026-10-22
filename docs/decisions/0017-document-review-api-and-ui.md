# 0017. Document review API and UI

- **Status:** Accepted
- **Date:** 2026-10-22

## Context

Manager uploads start as `PENDING_APPROVAL` and only a Super Admin may
approve or reject them, once, optionally replacing the proposed access
rules on approval (0010; specification decisions 33, 34 and 68). The
domain rules and the `approve_document` / `reject_document` use cases
existed, with authorization before the lookup and audited denials, but
there were no endpoints and no screen to use them. Two Super Admins could
also review the same document at the same moment: both would read it as
pending, and the later decision would silently overwrite the earlier one.

## Decision

- **Endpoints:** `POST /documents/{document_id}/approve` and
  `POST /documents/{document_id}/reject`, calling the existing use cases;
  the HTTP layer only translates. Both return the reviewed document as
  `DocumentResponse` (200, `Cache-Control: no-store`).
- **Errors:** 403 `Review not allowed` for anyone but a Super Admin, before
  the document is looked up, so an id cannot be probed; the denial is
  audited and committed on its own. 403 `Access denied` for unprovisioned
  callers, 401 without a Clerk session. 404 `Document not found`. 409
  `Document is not pending approval` for an approved or rejected document.
  422 for a malformed id or body.
- **Replacement rules:** approve takes an optional JSON body
  `{"access_rules": [...] | null}`. Omitted or `null` keeps the proposed
  rules; a list (at most 50, same rule format as uploads) replaces them;
  `[]` leaves no rules, so deny by default hides the document from everyone
  but Super Admins. Reject takes no body.
- **One transaction per review**, as for uploads: the new status, the rules
  and the `document.approve` / `document.reject` audit event commit
  together.
- **Row lock:** the use cases load the document with `get_for_update`
  (`SELECT ... FOR UPDATE`, a new `DocumentRepository` method). A second
  reviewer waits for the first commit, then sees the reviewed status and
  gets 409.
- **UI:** on the Documents screen a Super Admin sees a **Review** button on
  pending documents. The details dialog offers Approve, which keeps the
  proposed rules, and Reject, which needs a second confirming click because
  it is final. The buttons are disabled while a decision is sent. On
  success the list reloads; on 404 or 409 the dialog closes, a message
  explains it and the list reloads. Error bodies are not read
  (`apiPost`); the status is enough. Only `role` decides who sees the
  actions; job titles never do (0015).

## Consequences

- Approval and rejection are usable end to end; the Dashboard counts update
  the next time it opens.
- A malformed approve body is answered 422 before the role is checked, as
  for the job title endpoint (0015); no document is looked up, so nothing
  is revealed, but that attempt is not audited.
- Not audited: 404 and 409 answers to a Super Admin (no decision was made).
- Pending:
  - Showing the proposed access rules and editing them in the review
    dialog. `DocumentResponse` leaves rules out because a rule can name a
    user (0014), so this needs a Super Admin-only view.
  - Showing uploader names instead of hiding Clerk ids (0014).
  - A rejection reason.
  - A concurrent-review integration test and a lock timeout are deferred
    for the MVP, which has a single Super Admin.

## Alternatives considered

- **Checking the status with a conditional `UPDATE ... WHERE status =
  'pending_approval'`:** also prevents a double review, but moves the
  transition rule from the domain into SQL.
- **No lock:** concurrent reviews would both succeed, leaving two audit
  events and the later decision in force.
- **Reading the body after authorization, as uploads do (0013):** a
  hand-parsed body for one optional field; the job title endpoint already
  uses FastAPI's body validation.
- **Approve and reject from the table row without a dialog:** quicker, but
  a final rejection one click away from the file name is easy to trigger
  by mistake.
