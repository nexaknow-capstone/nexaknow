# 0013. Document upload API

- **Status:** Accepted
- **Date:** 2026-10-15

## Context

The upload use case (decisions 0009–0012) needed an HTTP contract the
frontend can call. The specification lets Managers propose access
policies within their scope and Super Admins modify them before approval
(roles table, decision 34), and makes access deny-by-default with explicit
deny overriding allow (section 5). It sets no default policy for a new
document.

## Decision

- **`POST /documents`, `multipart/form-data`,** with three required
  fields:
  - `file`: the document.
  - `owning_department`: chosen by the caller, then checked. Super Admin
    may choose any department; a Manager only their own.
  - `access_rules`: a JSON array of
    `{"effect", "subject_type", "subject_value"}` objects using the
    existing rule model (`allow`/`deny`; `role`/`department`/`user`), at
    most 50 rules. Manager rules must stay within their department and
    its users.
- **An empty `access_rules` array is valid, and no rule is ever added by
  the backend.** With deny by default, owning a department grants no read
  access: a Super Admin upload with no rules is listed only to Super
  Admins, and a Manager upload with no rules only to that Manager and
  Super Admins until a Super Admin sets rules on approval.
- **Authorization comes first.** The endpoint checks whether the caller
  may upload into the department, then parses the rules and checks a
  Manager's rule scope, and only then reads the upload configuration and
  the file. An unauthorized caller therefore always gets an audited 403,
  whatever else is wrong with the request (missing or empty fields
  included), and their file is never read,
  scanned or stored. Both checks are the use case's own
  (`authorize_uploader`, `authorize_access_rules`), not copies.
- **Department and rule values are trimmed**; values that are blank after
  trimming, or over 255 characters, are rejected. Matching stays exact
  otherwise.
- **The uploader is never taken from the request.** Identity, role and
  department come from the verified Clerk session and PostgreSQL; any
  client-supplied uploader, role, status, reviewer or content type is
  ignored. The stored content type comes from the file's content.
- **Filenames** keep only the last path segment (either `/` or `\`),
  trimmed; empty names, `.`/`..`, names over 255 characters and names
  with control characters are rejected. Files are stored under random
  keys, so the name never reaches the filesystem.
- **Size** is enforced by the backend with a bounded read against
  `DOCUMENT_MAX_UPLOAD_BYTES` (25 MiB by default). The production nginx
  allows `client_max_body_size 26m` on `/api/` as an outer boundary only.
- **Responses** use the listing's `DocumentResponse` (no storage key,
  hash or access rules), `{"detail": "..."}` errors, and
  `Cache-Control: no-store`:

  | Status | When | Committed |
  |---|---|---|
  | 201 | Uploaded: `pending_approval` (Manager) or `approved` (Super Admin) | document, rules and audit events |
  | 401 | No valid Clerk session | nothing |
  | 403 `Access denied` | Not provisioned, or a role Documents does not know | nothing |
  | 403 `Upload not allowed` | Employee, wrong department or out-of-scope rule; one message for all, so department membership is not revealed | the denial audit event |
  | 413 | Over the size limit | nothing |
  | 422 | For an authorized caller: invalid, missing or empty file, filename, owning department or access rules | nothing |
  | 422 `File was blocked by malware scanning` | Infected | the `document.upload_blocked` audit event |
  | 503 `File could not be scanned. Try again later.` | Scanner error, timeout or exception | the `document.scan_failed` audit event |
  | 503 `Uploads are not available` | Scanner or storage not configured | nothing |

- **One transaction per request.** If the commit fails after the file was
  stored, the endpoint rolls back and deletes the stored file, even if the
  rollback fails too, and returns 500. The commit error is the one raised;
  a rollback failure is attached to it as a note.

## Consequences

- The frontend upload form must send explicit rules instead of a
  sensitivity level; a full rule editor is a later frontend task.
- A process crash between storing the file and committing can still
  leave an orphaned file; a cleanup sweep is a later task.
- The form is read by a small dependency rather than declared as FastAPI
  form parameters, so missing or empty fields reach authorization instead
  of being rejected by FastAPI first. Because of that, the request body
  is documented by hand in the route's OpenAPI (same schema, all three
  fields required), and a test keeps it accurate.
- Starlette receives the whole multipart body before the endpoint runs,
  so outside nginx (local development) oversized bodies are still
  received before the backend rejects them.
- Not yet covered: upload rate limiting, alerting Super Admin about
  out-of-scope Manager attempts, duplicate detection.
- The pilot deployment (`deploy/docker-compose.yml`) has no ClamAV or
  document storage configured, so uploads there are refused with 503
  until both are added; decision 0012 still limits uploads to synthetic
  files.

## Alternatives considered

- **Derive a default rule from the owning department:** simpler forms,
  but it would grant read access the uploader never chose.
- **Sensitivity presets (General/Internal/Confidential):** not in the
  specification's access model and would duplicate the rule model.
- **Separate status codes for each 403 reason:** would let a Manager
  probe which users belong to their department.
