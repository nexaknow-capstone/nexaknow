# Demo account provisioning

How to give demo users a role and department so role-filtered document
listing can be tried. This follows decision 0007: roles and departments
live only in PostgreSQL, and every change goes through the audited
`POST /identity/users` endpoint. Do not insert `users` rows by hand or
with scripts; that would skip both authorization and the audit trail.

Run these steps only against the database you intend to change, and
never paste tokens, passwords or keys into chats, tickets or commits.

## 1. Create the people in Clerk

In the Clerk dashboard, create one account per demo person, for example
a finance Manager, a finance Employee and an HR Employee. Copy each
**User ID** (`user_…`); it is an identifier, not a secret.

## 2. Make sure a Super Admin exists

Only needed once per database. From `backend/`, with `DATABASE_URL`
pointing at the intended database:

    python -m app.identity.infrastructure.bootstrap_super_admin <your_clerk_user_id> <department>

This is the only path that does not go through the API, and it records no
audit event yet.

## 3. Provision each demo account

1. Sign in to the frontend as the Super Admin.
2. In the browser console run `await window.Clerk.session.getToken()`.
3. Open the backend's `/docs`, choose **Authorize** and paste the token
   there. Clerk tokens expire after about a minute, so fetch a fresh one
   when a call returns 401.
4. Call `POST /identity/users` once per account:

       {"user_id": "user_…", "role": "manager", "department": "finance"}

   Roles are `super_admin`, `manager` or `employee`. Use the same
   lowercase department names everywhere: access rules match them
   exactly, so `Finance` and `finance` are different departments.

A Super Admin may provision anyone; a Manager may provision only
Employees in their own department.

| Response | Meaning |
|---|---|
| 201 | Created and audited (`user.provision`) |
| 200 | Already provisioned with the same details; nothing written |
| 409 | Already provisioned with different details; changing a role or department is a separate operation |
| 403 | The caller may not provision this user |

Repeating a call with the same details is safe.

## 4. Verify

- Each demo user signs in to the frontend; their role and department come
  from `GET /identity/me`.
- Or, as the Super Admin, call `GET /identity/users/{user_id}`.
- Then call `GET /documents` as each user to see the role-filtered list.
