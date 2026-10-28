# 0023. User offboarding: disabling and re-enabling accounts

- **Status:** Accepted (scope and backend-only revocation approved by
  Martin, 2026-10-26)
- **Date:** 2026-10-26

## Context

The specification requires that "offboarding disables the account, revokes
sessions/tokens immediately, retains audit history and does not delete
enterprise documents" (section 5), and lists user disablement among the
audited events (section 16). Until now an account could only be removed
from PostgreSQL by hand, and nothing stopped a person whose Clerk session
was still valid. Sign-in happens in Clerk; every request reaches the
backend with a Clerk session token, and role and department are read from
PostgreSQL on each request (0006, 0007).

## Decision

- **Storage:** migration 0007 adds `users.disabled_at` (nullable
  timestamp). NULL means active, so every existing user stays active.
  Disabling keeps the row, role, department, documents, access rules and
  audit history.
- **Enforcement in one place:** every endpoint gets its caller from
  `get_active_user_id`, which verifies the Clerk session
  (`get_authenticated_user_id`) and then refuses a disabled account with
  403 `Account disabled`, auditing each attempt as `user.disabled_access`
  denied. A test walks every route and fails if one reads the Clerk
  session without this check. Knowledge, AI and the document lifecycle
  get their caller through Documents' `get_principal`, so they are
  covered as well.
- **Revocation is backend-only.** The Clerk session itself is not revoked
  (no call to Clerk). It stays valid in the browser until it expires, but
  from the account's next request every NexaKnow endpoint refuses it, so
  no data or Copilot answer can be obtained with it.
- **`PUT /identity/users/{id}/status`** with `{"active": true|false}`
  (strict boolean), Super Admin only. Refused: anyone else, including a
  disabled Super Admin (403, audited `user.disable` / `user.enable`
  denied, before the target is looked up), and changing your own account
  (409), which also means the last active Super Admin can never be
  disabled. An unchanged request changes and records nothing. Success is
  audited as `user.disable` or `user.enable`.
- **Responses** of the user-management endpoints include `active`. The
  Users screen shows a "Disabled" badge, asks for confirmation before
  disabling and offers "Re-enable account". A disabled person who opens
  the app sees "Your account has been disabled" and can only sign out.

## Consequences

- A disabled user's pending deletion requests and uploads stay as they
  are; a Super Admin decides on them as usual.
- Pending: reassigning a departed uploader's documents to an administrator
  (section 5) and automatic Clerk session revocation. Both can be added
  without changing this contract.
- Sign-in and sign-out themselves happen in Clerk and are still not
  audited by NexaKnow (section 16); that needs Clerk webhooks.

## Alternatives considered

- **Also revoke the Clerk sessions** through the Clerk Backend API: closes
  the browser session as well, but adds an external call and a failure
  mode to offboarding. Not needed for the backend to refuse the account.
- **Deleting the user row:** would lose the link between the person and
  their audit history and documents, and could not be undone.
