# 0015. User job title

- **Status:** Accepted
- **Date:** 2026-10-22

## Context

The interface showed only a user's name, department and security role. A
realistic enterprise demo also needs each person's business title, such as
"CEO", which the specification does not define. A title is person-linked
employment information, which the specification counts as personal data
(section 12), so it should be exposed only where it is needed.

## Decision

- **`job_title` is optional profile data on the Identity user:** a nullable
  `users.job_title` column (`VARCHAR(100)`, migration `0004`) and an
  optional field on the domain `User`. Titles are trimmed; blank values,
  more than 100 characters and control characters are rejected.
- **It never affects authorization.** Roles and departments stay the only
  inputs to access decisions; `ActorProfile` (the contract other modules
  use, 0009) does not carry the title, and the frontend's role badge and
  navigation keep using the role.
- **Exposed** in `GET /identity/me` (the caller's own profile) and in the
  user-management responses (`job_title`, `null` when unset).
- **Changed only by a Super Admin** through
  `PUT /identity/users/{user_id}/job-title` with `{"job_title": "..." | null}`
  (`null` clears it). Others get 403 before the target is looked up, so they
  cannot learn whether a user exists; a Super Admin gets 404 for an unknown
  user. Every change and denial is audited as `user.job_title_change`;
  the change and its audit event commit together.
- **Provisioning ignores the title:** an existing user counts as "the same"
  when role and department match (keeping 0007's idempotency).

## Consequences

- Existing users have no title until a Super Admin sets one.
- A Manager can manage Employees in their department (0007) but cannot set
  their titles.
- Pending: whether people may edit their own title, and whether titles
  should come from an HR source instead.

## Alternatives considered

- **Operator command instead of an endpoint:** quicker, but outside the
  audited, authorized API, and unusable from an admin screen.
- **A data migration setting a specific user's title:** environment-specific
  data baked into schema history.
- **Reading the title from Clerk metadata:** two sources for user data drift,
  the reason 0007 keeps roles and departments in PostgreSQL.
