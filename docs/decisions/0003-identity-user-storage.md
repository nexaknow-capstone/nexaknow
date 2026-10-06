# 0003. Identity user storage

- **Status:** Accepted
- **Date:** 2026-10-05

## Context

The Identity domain `User` has an id, a role (Super Admin, Manager or
Employee) and a department. The specification's data model requires
users, roles and departments (section 24), but does not decide whether
roles and departments are stored as columns or as separate tables. The
Final Project Report's ERD used a separate `Roles` table; that report is
historical context, not a requirement.

## Decision

Store each user in a `users` table with `role` and `department` as text
columns. The role column holds the domain `Role` enum value
(`super_admin`, `manager`, `employee`).

## Consequences

- The table matches the current domain `User` with no extra joins.
- Mapping converts the role text to and from the `Role` enum; an unknown
  role value in the database is an error, not silently accepted.
- When roles gain their own permissions or departments gain their own
  data, separate tables will be introduced through a migration and a new
  decision.

## Alternatives considered

- **Separate `roles` and `departments` tables now:** closer to the final
  model, but adds tables and joins before any requirement uses them.
- **PostgreSQL native enum type for role:** stricter at the database
  level, but changing the set of roles then requires an enum migration.
