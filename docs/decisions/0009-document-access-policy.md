# 0009. Document access policy

- **Status:** Accepted
- **Date:** 2026-10-12

## Context

The specification governs document visibility by role, department,
specific user and document/section policies, with explicit deny
overriding broader permission and restricted documents never listed
(section 5, decisions 27–28). It assigns "access policies" to the
Documents module and "authorization decisions" to Identity & Access
(section 7). Managers propose access policies within their scope and
cannot alter another department; Super Admin can modify proposed
policies before approval (roles table, decision 34).

## Decision

- **Documents owns its access rules and evaluates document visibility.**
  Identity supplies the authenticated actor's role and department through
  a small application-layer contract; Documents keeps its own `Principal`
  type and never depends on Identity domain types.
- A rule is an **allow** or **deny** for a **role**, a **department** or a
  **user**. Evaluation is deny-by-default: a document is visible only if
  at least one allow rule matches the principal and no deny rule matches.
- This slice implements **document-level** rules only. Section-level
  rules are deferred until extraction preserves document structure.
- **Managers may propose rules only for their own department and users
  within it.** Super Admin can replace proposed rules before approving.
- **Administrative listings:** Super Admin can see all documents.
- **RAG content access is separate.** Super Admin listing rights do not
  grant unrestricted retrieval or answer content; how retrieval enforces
  policies, including for Super Admin, must be defined and recorded
  before retrieval is implemented.

## Consequences

- The same rule must later filter retrieval in SQL before any content
  reaches the model (section 8).
- Department-change revocation and cross-department review alerts
  (section 5) are not implemented in this slice.

## Alternatives considered

- **Identity evaluates document access:** Identity would need to know
  about documents and their policies, coupling the modules.
