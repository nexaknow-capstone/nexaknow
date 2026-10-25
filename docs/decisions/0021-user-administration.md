# 0021. User administration

- **Status:** Accepted
- **Date:** 2026-10-25

## Context

The Users screen showed hardcoded sample people and faked role changes in
the browser. The specification gives the Super Admin the management of
users, roles and departments and audits role and department changes
(sections 4 and 16); Managers manage Employees within scope but "cannot
promote Employees to Manager or alter another department". Decision 0007
requires role and department changes to be a separate, audited operation.
Names and emails live only in Clerk; PostgreSQL holds the Clerk id, role,
department and job title.

## Decision

- **`GET /identity/users`**, Super Admin only: every user from PostgreSQL,
  ordered by role, department and id, with `name` and `email` looked up in
  Clerk through the existing Clerk SDK and secret (`ClerkContactDirectory`
  behind a `ContactDirectory` port). Names are display data only and never
  used for authorization; when Clerk does not know a user, has no secret
  or fails, they are `null` and the list still loads. Refusals return 403
  and are audited as `user.list` denied; successful reads are not audited.
- **`PUT /identity/users/{id}/access`** with `{role, department}`, Super
  Admin only. Refused: anyone else (403, audited `user.access_change`
  denied, before the target is looked up), changing your own access (409),
  demoting the last Super Admin (409; all Super Admin rows are locked
  before counting so concurrent demotions cannot both pass). Departments
  are trimmed and lowercased (0016). An unchanged request changes and
  records nothing; a change is audited `user.access_change` success. The
  new role applies from the user's next request, because every request
  reads it from PostgreSQL.
- Managers keep the provisioning rights of 0007 (Employees of their own
  department) but cannot change anyone's role or department.
- **The Users screen** uses these endpoints, provisioning
  (`POST /identity/users`) and the job-title endpoint (0015). It shows
  success only after the backend answers and translates only the
  backend's fixed messages.

## Consequences

- Each list request calls Clerk once (at most 500 ids); acceptable for the
  MVP's handful of users.
- Offboarding (disabling accounts, revoking sessions) is still not
  implemented.

## Alternatives considered

- **Ids only, no Clerk lookup:** safe but unusable for administrators.
- **Copying names into PostgreSQL:** a second store of personal data that
  drifts from Clerk.
- **Manager role changes within their department:** contradicts the
  specification ("cannot promote Employees to Manager").
