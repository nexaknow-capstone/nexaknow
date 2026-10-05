# 0006. Clerk authentication in the backend

- **Status:** Accepted
- **Date:** 2026-10-05

## Context

The specification uses Clerk for authentication and keeps authorization
in the backend (section 13, decision 54). Until now the Identity
endpoint trusted a caller-supplied `actor_id` (decision 0005).

## Decision

- The backend verifies the Clerk session token on each protected request
  with the official `clerk-backend-api` SDK (`authenticate_request`),
  accepting session tokens only. Verification lives in the Identity
  inbound adapter (`adapters/inbound/authentication.py`); configuration
  lives in `infrastructure/clerk_config.py`.
- Configuration comes from server-side environment variables:
  `CLERK_SECRET_KEY` and `CLERK_AUTHORIZED_PARTIES` (required) and
  `CLERK_JWT_KEY` (optional, for verification without calling Clerk).
  `authorized_parties` is required because Clerk recommends it to
  prevent CSRF.
- **`users.id` stores the Clerk user id** (the token's `sub` claim), so
  the verified identity refers directly to the Identity user. No
  separate mapping table is used.
- A request without a valid session token returns `401 Not
  authenticated`, with no token or failure details.
- An authenticated user without a `users` record is denied (`403`): they
  are known to Clerk but have no rights in the application.
- Clerk decides only who the caller is. Roles, departments and
  `can_manage_user()` remain the source of authorization decisions.

## Consequences

- `actor_id` is no longer accepted from the client; decision 0005 item 1
  is resolved.
- Users must exist in the `users` table with their Clerk user id before
  they can do anything. Provisioning and synchronization from Clerk are
  not implemented yet and will be a separate decision.
- Tests replace Clerk verification at the authentication dependency;
  they never call Clerk.
- MFA for Super Admin (decision 55) is not enforced by this change.

## Alternatives considered

- **Separate internal user id with a Clerk id column:** decouples our ids
  from Clerk, but needs a lookup and provisioning before anything works.
- **Verifying JWTs manually with a JWT library:** possible, but the
  official SDK already handles keys, claims and authorized parties.
