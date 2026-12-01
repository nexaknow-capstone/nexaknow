# 0035. Audit log filters and the department recorded with each event

- **Status:** Accepted (date range, user and department filters, recording
  the actor's department from now on without backfill, and names on the
  audit log approved by Martin, 2026-11-30)
- **Date:** 2026-11-30
- **Supersedes:** in part 0019 (the filters of `GET /audit/events`, the
  fields it returns, and actor ids shown without names); in part 0008 (the
  fields of an audit event)

## Context

After the prototype demonstration, the reviewer asked for audit reporting
with a date range and filters for user, activity type and status
(post-demo items F1 and F2). `GET /audit/events` (0019) filtered only by
action and outcome, and showed actors as Clerk ids.

A department filter needs the department of the actor **when the event
happened**. Audit events (0008) stored only the actor id. A user's
department can change (0021), so deriving it from the current `users` row
would attribute past events to a department the actor may not have
belonged to then. 0019 had already rejected showing current roles next to
old events for the same reason.

Recording the department reliably was possible: every audit event in the
application is written through `SqlAlchemyAuditLog` (the request
dependency, the purge runner and the ledger replay), always with the real
acting user's id, and Identity already gives other modules a user's
department through its application layer (`get_user_department`, used by
Documents since 0009).

## Decision

- **Each new event records the actor's department at that moment.**
  `SqlAlchemyAuditLog.record` asks Identity for the actor's department in
  the same transaction, through Audit's own `ActorDirectory` port and its
  `IdentityActorDirectory` adapter (the pattern of Documents'
  `IdentityUserDirectory`). The value is stored as Identity holds it (a
  canonical department id, 0034). The lookup does not autoflush, so the
  caller's pending changes are not written earlier than before.
- **No department is ever inferred.** An actor without an account (an
  unprovisioned caller, a system job such as `system:retention`) records
  NULL.
- **Historical events are unchanged.** Migration 0009 only adds the nullable
  column `audit_events.department`: every event recorded before it keeps
  NULL, nothing is backfilled or updated, and the table stays append-only.
  Its downgrade drops only that column.
- **Filters on `GET /audit/events`**, all applied in the database query
  before the 200-event limit, and combinable with each other:
  - `action` and `outcome`, as before;
  - `actor`: an actor id, matched exactly;
  - `department`: a department id, matched exactly. Only events that
    recorded a department can match: **events without a department (all
    events from before this decision) never match a department filter**;
  - `from` (included) and `to` (excluded): ISO times that must carry a
    timezone, compared as instants.
  A time without a timezone, or a `from` not before `to`, is refused with
  422. The role is checked first, so a refused caller is still audited
  (403) whatever the filter.
- **The response adds `department`**, null when none was recorded.
- **Unchanged:** Super Admin only (specification section 4, 0019), refusals
  audited and successful reads not, newest first with a stable order, at
  most 200 events, no paging, `Cache-Control: no-store`. The outcomes are
  `success`, `denied` and `failed` (0020).
- **The Audit log screen** adds Period (any time, today, last 7 days, last
  30 days, this month, this year, or custom dates whose start and end days
  are both included), Person and Department filters, and a Department
  column that says "Not recorded" when none was recorded. Periods follow
  the viewer's local calendar and are sent as UTC instants. Names come from
  `GET /identity/users` (Super Admin only, as the audit log) and are shown
  beside the actor id; when the list cannot be read, or the actor has no
  account, only the id is shown. A department filter shows a note that
  events without a department are not included.

## Consequences

- A department filter is complete only for events recorded after migration
  0009 is applied; older events stay visible without a filter and through
  the other filters, but never under a department. The report and demo
  must say so.
- The recorded department is the actor's, not the target's: a Super Admin
  in `it` changing a Finance user records `it`.
- Each recorded event costs one primary-key lookup of the actor in the
  same transaction.
- Names are today's names from Clerk, for display only; they are not part
  of the evidence, which is still the stored actor id.
- There is still no index on `occurred_at` or `department`; at the current
  volume none is needed, and adding one is a separate migration.
- Department and person options come from the current users; a department
  that no longer has any user is not offered, although its events remain.

## Alternatives considered

- **Filtering by the actor's current department:** would rewrite which
  past events belong to a department whenever someone moves, presenting
  today's data as evidence (rejected for roles in 0019).
- **Backfilling historical events from the current users table:** the same
  problem, applied permanently to stored evidence.
- **Passing the department from every call site:** about 60 call sites in
  four modules would each have to supply it, and a missed one would record
  NULL silently; one adapter that every event already passes through is
  more reliable.
- **Reading the `users` table directly from Audit:** would couple Audit to
  Identity's storage; the application-layer lookup keeps the boundary of
  0009.
- **Paging:** not needed for the demonstration; the filters narrow the 200
  newest matching events.
