# 0019. Audit log read API and UI

- **Status:** Accepted. Superseded in part by 0035: the audit log is also
  filtered by user, department and period, events record the actor's
  department from then on, and actors are shown with their names
- **Date:** 2026-10-22

## Context

Audit events are written to `audit_events` (0008) for provisioning, job
titles, uploads, scans and reviews, but nothing could read them: the
`AuditLog` port is append-only and 0008 left "audit queries for Super
Admin" for later. The Audit log screen showed seven invented events from
a browser mock, with fields the backend never records (actor names and
emails, role at the time, free-text detail, a `failed` outcome) and with
access decided in the browser. The specification gives Super Admins the
audit logs (primary capabilities) and audits unauthorized access attempts
(section 16).

## Decision

- **A separate read port, `AuditTrail.list_recent(action, outcome,
  limit)`**, beside the unchanged write port `AuditLog.record`. Code that
  records events cannot read them, and nothing can change or delete them.
  `SqlAlchemyAuditTrail` implements it; rows are mapped back through the
  domain `AuditEvent`, so an unknown stored outcome is an error, not data.
- **`list_audit_events`** allows only the role `super_admin`. The role
  comes from Identity's `ActorProfile` (0009); a verified Clerk user with
  no account counts as refused. **Every refusal is audited** as
  `audit.read` `denied` (no target) and committed on its own; successful
  reads record nothing.
- **`GET /audit/events`** returns exactly the stored fields: `id`,
  `occurred_at` (UTC), `actor_id`, `action`, `outcome`, `target_id`.
  Newest first, ties broken by id. Optional filters: `action` (dotted
  lowercase name, at most 64 characters), `outcome` (`success` or
  `denied`) and `limit` (1–200, default 200; 200 is the server maximum).
  403 `Audit access not allowed`, 401 without a session, 422 for invalid
  filters; `Cache-Control: no-store`.
- **The Audit log screen uses it** through `api/audit.ts`, which checks
  every field and keeps only the stored ones. It shows time, actor id,
  action (a label for known names, otherwise the stored name), outcome and
  target, with loading, empty, error, retry and sign-in states, and no
  mock fallback. The audit part of the browser mock is removed; Chat keeps
  `mockApi.ask`.

## Consequences

- Actors and targets appear as Clerk user ids and document or user ids.
  Names need a Clerk lookup that is not decided yet (see the Users screen).
- Invalid filters get 422 before the role is checked, as for the job title
  endpoint (0015); no events are read, but that request is not audited.
- No paging: only the newest 200 matching events can be seen. There is no
  index on `occurred_at` yet; adding one needs a migration.
- Still pending from 0008: database-level protection against changing
  audit rows, retention (3 years by default, section 32), and audit
  events for sign-in and logout.

## Alternatives considered

- **Adding a read method to `AuditLog`:** every module that records events
  would also be able to read the whole trail.
- **Auditing successful reads too:** each page view would add an event,
  and the screen would fill with its own reads.
- **Showing names and roles from the current `users` table:** a role
  shown next to an old event would be today's role, not the role at the
  time, presented as evidence.
- **Cursor paging:** more API surface than the demo needs; the limit and
  filters cover it for now.
