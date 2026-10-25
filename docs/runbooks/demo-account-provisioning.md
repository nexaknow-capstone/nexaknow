# Demo account provisioning

How to set up demo users and walk through the product: provisioning,
approval, deletion, offboarding and the Copilot. Roles and departments
live only in PostgreSQL (decision 0007), and every change goes through an
audited endpoint or the Users screen that calls it. Do not insert `users`
rows by hand or with scripts; that would skip both authorization and the
audit trail.

Migrations 0007 (offboarding) and 0008 (conversation history) must be
applied first; follow `local-database-migration.md` (backup, then
approval).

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

1. Sign in to the frontend as the Super Admin and open **Users**.
2. Under **Give a Clerk user access**, paste the exact Clerk user id
   (`user_…`, no spaces), choose the role and type the department, then
   **Add user**. The list reloads with the new person.

Roles are `super_admin`, `manager` or `employee`. Departments are stored
lowercase and trimmed (decision 0016), so `Finance` and `finance` are the
same department; use the same name in access rules.

The screen calls `POST /identity/users`. The endpoint can also be called
from the backend's `/docs` (**Authorize** with a fresh token from
`await window.Clerk.session.getToken()` in the browser console; tokens
expire after about a minute). A Super Admin may provision anyone; a
Manager may provision only Employees in their own department, and only
through the API.

| Response | Meaning |
|---|---|
| 201 | Created and audited (`user.provision`) |
| 200 | Already provisioned with the same details; nothing written |
| 409 | Already provisioned with different details; changing a role or department is a separate operation |
| 403 | The caller may not provision this user |

Repeating a call with the same details is safe.

## 4. Set business titles and change access (optional)

As the Super Admin, open **Users**: each person's row has **Role**,
**Department** and **Job title**; **Save changes** stores them (your own
role and department cannot be changed). Your own title can also be set
under **Profile**.

The title is display data only and never changes what anyone may access
(docs/decisions/0015). Changes are audited as `user.job_title_change` and
`user.access_change`; the new role applies from the person's next
request.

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

## 8. Try offboarding (docs/decisions/0023)

1. As the Super Admin, open **Users**, choose **Disable account** on a demo
   person and then **Confirm disable**. The row shows **Disabled**.
2. That person, still signed in to Clerk, reloads the app: they see "Your
   account has been disabled" and can only sign out. Every API call they
   make is refused with 403 and audited as `user.disabled_access`.
3. **Re-enable account** restores access on their next request. Both
   changes appear in the **Audit log** (`user.disable`, `user.enable`).

Their Clerk session itself is not revoked; NexaKnow refuses it.

## 9. Try the Copilot (synthetic documents only)

1. Configure OpenAI as described in `openai-integration-test.md` (your
   own key in the untracked `.env`, never committed) and restart the
   backend.
2. Upload and approve a synthetic document. On the **Documents** screen
   (reload it to refresh), an approved document says whether it is
   "Available to the Copilot"; indexing runs every
   `KNOWLEDGE_INDEXING_INTERVAL_SECONDS` (60 by default). Without a provider it says "Waiting: the AI provider is not
   configured yet"; an unreadable file gives a reason. A Super Admin can
   choose **Prepare for the Copilot again** in the document's details.
3. As an Employee of that department, ask a question in **Copilot**: the
   answer cites the document. Ask about something the documents do not
   say: the Copilot refuses instead of guessing. An Employee of another
   department gets no answer from it.
4. Ask a follow-up ("and for managers?") in the same conversation. The
   conversation appears on the left; open it again later, or **Delete** it
   (**Confirm delete**).
5. Move that Employee to another department (Users screen) and reopen the
   conversation: the earlier answer is shown as hidden, because its source
   is no longer theirs to see (decision 60).
6. The **Audit log** shows `ai.ask` for each question (never its text) and
   `ai.conversation_delete` for deletions.

## Known limitations

- Sign-in and sign-out happen in Clerk and are not in NexaKnow's audit log.
- A Manager's proposed access rules can be replaced on approval only
  through the API (section 6).
- Document versions/replacement, duplicate detection, comparison and
  report generation are not implemented yet.
