# 0020. Document deletion lifecycle

- **Status:** Proposed — not yet formally accepted into the specification
  (implemented; product decisions 1–38 approved by Martin, 2026-10-25)
- **Date:** 2026-10-25

## Context

Specification §6, §16 and §32 and register decisions 64, 65 and 68 require
soft deletion first, hard deletion after configured retention, Manager
requests approved by a Super Admin, and audited deletion. They do not set a
document retention period and say nothing about restore, reasons, early
purge or backups. 0010 left deletion open; 0014 removed a browser-only mock.
Deletion must precede RAG so soft-deleted content never reaches it.

## Decision

- **Deletion state is separate from approval status** (`Document.deletion`,
  migration 0005). Restore returns the same status, review data and access
  rules.
- **Super Admin:** soft-deletes pending, approved or rejected documents
  with a reason (a pending request is closed as approved with resolution
  `direct_delete`); approves or rejects Manager requests; is the only role
  that restores, and only while the purge has not started; may order an
  early permanent deletion of a soft-deleted document, with a reason.
  Restore cancels an early purge that has not started.
- **Manager:** requests deletion of documents of their department that they
  can see, with a reason of 1–500 characters, at most 5 requests per 15
  minutes (Manager requests only); cancels their own pending request; sees
  only status and dates of their own requests, never purge details. One
  pending request per document. The document stays available until
  approval.
- **Visibility:** soft-deleted documents leave every listing for every
  role (`is_listed_for` and the SQL filter), cannot be downloaded, and must
  be excluded from all retrieval and indexing. Super Admins see them in
  `GET /documents/deleted`.
- **Downloading:** `GET /documents/{id}/content` applies the listing rule;
  unknown and invisible documents get the same 404; downloads and refusals
  are audited (`document.download`).
- **Retention:** `DOCUMENT_RETENTION_DAYS`, default 30, pending legal and
  contractual validation; `purge_after` is fixed at deletion.
- **Purge:** an in-process worker (`DOCUMENT_PURGE_WORKER_ENABLED`, off by
  default) recovers overdue, failed or interrupted purges at startup, then
  runs daily at `DOCUMENT_PURGE_RUN_AT_UTC` (15:00). A purge runs in three
  transactions: mark `in_progress` (irreversible from then on); delete the
  file, verify it is gone, record the ledger entry, delete the row (rules
  and requests by cascade) and audit success; on any error mark `failed`
  with a safe code and audit `failed`. Retried daily without limit;
  `in_progress` older than 30 minutes is interrupted and resumed. Rows are
  locked with `SKIP LOCKED` and a PostgreSQL advisory lock keeps one
  scheduler. Success is reported only after verification.
- **Audit:** every action and refusal with the document id as target; no
  filenames, reasons or storage keys. `AuditOutcome` gains `failed`
  (partly supersedes 0019).
- **Purge ledger:** one entry per purge (document id, storage key, time,
  kind), no filenames or reasons, kept outside restorable backups. After a
  backup restore, `python -m app.documents.infrastructure.reapply_purge_ledger`
  removes purged documents the restore brought back, before users or
  indexing see data.
- **Early permanent deletion deviates from specification decision 65 and
  §32** by explicit product decision; the specification requires a formal
  update.

## Consequences

- Removal is guaranteed for primary storage and the database only. Nightly
  S3 bundles keep copies for about 37 days and EBS snapshots for 7; the
  ledger prevents resurrection but does not delete those copies. All
  periods pending legal and contractual validation.
- **Ledger storage:** implemented as a local folder
  (`DOCUMENT_PURGE_LEDGER_DIR`) for development. The production S3 ledger
  (a separate, non-expiring bucket with a scoped, delete-free policy, per
  Fahim) needs an S3 adapter and the `boto3` dependency, which is not yet
  approved; until then the worker stays off in production. Without a
  configured ledger every purge fails closed (`ledger_unavailable`).
- The backend uses the EC2 instance role; its broader inherited
  permissions are a known risk, to be narrowed after the MVP.
- Rate limiting is per process: correct for the single backend process.
- Pending Fahim: container metadata-credential check, purge-failure alert
  (log event `purge of <id> failed: <code>`), restore drill with ledger
  re-application.

## Alternatives considered

Host cron (rejected: the worker runs in the backend); deletion as status
values (restore could not return the previous status); request columns on
`documents` (no history of reasons); rewriting backups (fragile); a ledger
inside the database (restored with old backups); unverified hard delete.
