# 0008. Audit events

- **Status:** Accepted. Superseded in part by 0035: an event also records
  the actor's department when it is recorded (NULL for earlier events and
  for actors without an account)
- **Date:** 2026-10-05

## Context

The specification requires audit logs of security, access,
administrative, document and AI-related events, including user creation
and role or permission changes (section 16), kept distinct from
technical observability, with a configurable 3-year default retention
(section 32). Audit is its own business module (section 7).

## Decision

- Audit events live in the **Audit module** (`backend/src/app/audit/`).
  Other modules record events only through its application layer
  (`record_event` and the `AuditLog` port).
- An event holds: a unique id, a timezone-aware UTC time, the actor id,
  an action name (for example `user.provisioned`), an outcome
  (`success` or `denied`) and an optional target id. Secrets and tokens
  are never recorded.
- The `AuditLog` port is **append-only**: it can record events but not
  change or delete them.
- Events are stored in the `audit_events` table (migration `0002`).
- The SQLAlchemy audit log never commits. A module that changes data and
  audits it passes the **same session** to both repositories, so the
  change and its audit event are committed or rolled back together.

## Consequences

- Provisioning, and later other sensitive actions, can be audited
  without the Identity module depending on audit storage details.
- Identity's `provision_user` records events through the `AuditLog`
  port, which it receives as a parameter (decision 0007).
- Not yet implemented: extra event details (such as the assigned role), database-level protection
  against updating or deleting audit rows, retention, and audit queries
  for Super Admin.

## Alternatives considered

- **Audit records inside each module:** simpler at first, but scatters
  the audit trail and couples every module's storage to auditing.
- **Writing audit events to application logs:** logs are technical,
  rotated and not transactional with the data change.
