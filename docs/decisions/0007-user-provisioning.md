# 0007. User provisioning

- **Status:** Accepted
- **Date:** 2026-10-05

## Context

Clerk authenticates users (decision 0006), but the backend only lets a
user act when a `users` record with a role and department exists. The
specification makes Super Admin responsible for users, roles and
departments, lets Managers manage Employees in their scope, audits role
and permission changes (section 16), and has no in-product access
request feature (decision 24).

Clerk's documentation describes storing roles in `publicMetadata` and
exposing them through custom session claims, calling this a workaround
for apps not using Clerk Organizations. `unsafeMetadata` can be changed
from the browser. Custom claims are limited to 1.2KB and can be up to
60 seconds stale.

## Decision

- **Role and department are owned by the backend**, stored in `users`,
  and never read from Clerk metadata, token claims or client input.
  Clerk supplies only the verified user id.
- **Provisioning is admin-driven:** `provision_user` lets an actor
  provision a Clerk user only if the actor could manage that user under
  the existing rule (`can_manage_user`). A Super Admin may provision
  anyone; a Manager only Employees in their own department.
- **The first Super Admin** is created by an operator with the
  server-side command
  `python -m app.identity.infrastructure.bootstrap_super_admin`, which is
  not reachable over HTTP.
- **Idempotency:** provisioning an existing user with identical details
  returns the existing user and writes nothing. Provisioning an existing
  user with different details is refused (`UserAlreadyProvisioned`);
  changing a role or department is a separate, audited operation.
- Signed-in users without a record keep receiving `403` until an
  administrator provisions them; they ask an administrator outside the
  product (decision 24).

## Consequences

- No Clerk webhooks or synchronization are needed for the MVP.
- Provisioning is exposed as `POST /identity/users`. Each request is one
  transaction: the new user and its `user.provision` audit event are
  committed together; denied attempts commit only their audit event
  (decision 25); any other failure rolls everything back.
- The bootstrap command does not record an audit event yet.
- Removing users from Clerk does not yet disable the local user;
  offboarding (section 5) is a later step.

## Alternatives considered

- **Roles in Clerk `publicMetadata`:** less backend code, but role
  changes would happen in Clerk's dashboard, outside the backend's rules
  and audit trail, and could be stale in the token.
- **Automatic provisioning on first sign-in:** no role or department can
  be assigned safely without an administrator's decision.
