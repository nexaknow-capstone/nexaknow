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

## 4. Set business titles (optional)

As the Super Admin, open **Profile** in the frontend, enter your title
(for example `CEO`) and choose **Save job title**; leave it empty to remove
it. The header shows the new title at once (docs/decisions/0018).

For other people, call `PUT /identity/users/{user_id}/job-title`, for
example `{"job_title": "CEO"}`; `{"job_title": null}` clears it. Swagger at
`/docs` needs a fresh Clerk token: tokens expire after about a minute, and
an expired one is answered 401.
The title is display data only and never changes what anyone may access
(docs/decisions/0015). Changes are audited as `user.job_title_change`.

## 5. Verify

- Each demo user signs in to the frontend; their role, department and job
  title come from `GET /identity/me`.
- Or, as the Super Admin, call `GET /identity/users/{user_id}`.
- Then call `GET /documents` as each user to see the role-filtered list.

## 6. Try the approval workflow

Use synthetic documents only.

1. Sign in as a Manager and upload a file on the Documents screen, with an
   access rule for their own department. It appears as Pending approval;
   Employees do not see it yet.
2. Sign in as the Super Admin. The pending document shows a **Review**
   button; open it and choose **Approve** (keeps the Manager's proposed
   rules) or **Reject**, then **Confirm rejection** (final).
3. Sign in as an Employee of that department: an approved document is now
   listed; a rejected one never is.
4. As the Super Admin, open **Audit log**: the newest event is
   `document.approve` or `document.reject` with the Super Admin's Clerk id
   as actor (docs/decisions/0017, 0019). A Manager or Employee who calls
   the review endpoints gets 403 and a `denied` event; one who calls
   `GET /audit/events` gets 403 and an `audit.read` `denied` event.

To replace the proposed rules on approval, call
`POST /documents/{document_id}/approve` from `/docs` with a body such as
`{"access_rules": [{"effect": "allow", "subject_type": "department",
"subject_value": "finance"}]}`; the screen does not offer this yet.

## 7. Try deletion (synthetic documents only)

1. As the Manager, open a finance document and choose **Request deletion**
   with a reason. It stays visible and shows "Deletion requested".
2. As the Super Admin, open **Deletion requests and deleted documents** on
   the Documents screen: approve or reject the request, or open any document
   and choose **Delete document** with a reason. Employees no longer see it,
   and its download returns 404.
3. Under **Deleted documents**, **Restore** brings it back with the same
   status and access rules, until the permanent deletion starts.
4. **Delete permanently now** (with a reason) reports success only after the
   backend verified the file and record are gone. It needs
   `DOCUMENT_PURGE_LEDGER_DIR` set; without it the purge is shown as failed
   and retried. Every step appears in the **Audit log**.
5. After restoring any database backup, run
   `python -m app.documents.infrastructure.reapply_purge_ledger --ledger-dir <folder>`
   (dry run), then with `--apply`, before starting the backend.

## 8. Try the Copilot (synthetic documents only)

1. In your untracked `.env`, set `OPENAI_API_KEY` (never commit it),
   `OPENAI_CHAT_MODEL` (the model you chose) and
   `KNOWLEDGE_INDEXING_ENABLED=true`; restart the backend. Migration 0006
   must be applied first (backup and approval as in
   `local-database-migration.md`).
2. Upload and approve a synthetic document; within a minute its index state
   becomes `indexed` (`GET /knowledge/status`).
3. As an Employee of that department, ask a question in **Copilot**: the
   answer cites the document. Ask about something the documents do not say:
   the Copilot refuses instead of guessing. An Employee of another
   department gets no answer from it.
4. Every question appears in the **Audit log** as `ai.ask`, without its text.
