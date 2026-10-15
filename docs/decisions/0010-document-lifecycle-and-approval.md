# 0010. Document lifecycle and approval

- **Status:** Accepted
- **Date:** 2026-10-12

## Context

Uploaders are Super Admins and Managers; Manager uploads enter Pending
Approval and require Super Admin review before reaching RAG (section 6,
decision 33). Approval is one-time until replacement or deletion
(decision 68). The audit list includes document rejection (section 16),
but the stages table has no rejected stage.

## Decision

- **Super Admin uploads are approved immediately** and audited as such.
- **Manager uploads start as `PENDING_APPROVAL`.** Only a Super Admin can
  approve or reject them, and only while pending. On approval the Super
  Admin may replace the proposed access rules (decision 34).
- **`REJECTED` is a final status.** Rejection is audited.
- This slice uses `PENDING_APPROVAL`, `APPROVED` and `REJECTED`. The
  processing stages (Processing, Indexed, Available, Processing Failed)
  are added with document processing.

## Consequences

- Replacement, versions, soft and hard deletion, and Manager deletion
  requests (decisions 37, 64–67) are later slices.
- Rejected documents are kept for the record; what happens to their
  stored files follows the retention decisions, which are still open.
