# 0005. Temporary Identity API behaviour before authentication

- **Status:** Item 1 superseded by 0006 (Clerk authentication); item 2
  still open
- **Date:** 2026-10-05

## Context

The first Identity endpoint, `GET /identity/users/{target_id}`, was built
before Clerk authentication and before the project's standardized API
error format (specification section 21) exist. Two security-relevant
behaviours follow from that.

## Decision

1. **The actor is a caller-supplied `actor_id` query parameter.** It is
   used only to exercise the backend flow (session, repository, use case,
   domain rule) end to end. The specification forbids trusting
   client-provided identity claims without server validation (section
   13), so this endpoint must not be exposed outside local development
   until the actor comes from Clerk-verified authentication.
2. **Not found and forbidden are distinguishable.** An unknown user
   returns `404 User not found`; a user the actor may not manage returns
   `403 User management not allowed`. A non-Super-Admin caller can
   therefore learn whether a user ID exists outside their scope.
   Decision 23 asks for denials without revealing restricted details.

## Consequences

- When Clerk authentication is implemented, `actor_id` is removed from
  the request and taken from the verified session.
- At that point, and when the standardized API error format is defined,
  decide whether non-Super-Admin callers should receive the same
  response for "not found" and "not allowed", and update this decision.
- Errors use FastAPI's default `{"detail": ...}` body until the
  standardized error format is defined.
