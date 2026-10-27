# 0027. Super Admin retrieval in the Copilot

- **Status:** Accepted (business policy confirmed by Martin, 2026-10-27)
- **Date:** 2026-10-27

## Context

Decision 0009 lets the Super Admin list every document for administration,
and states that "Super Admin listing rights do not grant unrestricted
retrieval or answer content; how retrieval enforces policies, including for
Super Admin, must be defined and recorded before retrieval is implemented".
Decision 0022 then took the documents a caller may retrieve from the listing
rule (`is_listed_for`), restricted to approved, not deleted documents. Since
that rule returns true for every Super Admin, the Super Admin's Copilot could
draw on every approved document, without that ever being decided or tested
on purpose.

The business has now decided: the Super Admin represents the CEO and may
retrieve any approved, non-deleted corporate document through the Copilot,
regardless of access rules. Everyone else follows the existing rules.

## Decision

- **A dedicated retrieval rule**, `is_retrievable_for(document, principal)`
  in the Documents domain, separate from listing and management:
  - only **approved, not deleted** documents, for every role: pending,
    rejected and soft-deleted documents are never retrieved, not even by
    the Super Admin or the Manager who uploaded them;
  - the **Super Admin** retrieves all of them, whatever their access rules:
    department and user rules, and explicit denies on the `super_admin` role
    or on the Super Admin's own user, do not restrict Super Admin retrieval;
  - **everyone else** retrieves exactly what `can_view` allows (an
    applicable deny wins; no rules means nobody), unchanged.
- `DocumentsSource.retrievable_ids` applies this rule to the documents the
  caller may list. The rule also decides which earlier answers stay visible
  when a conversation is reopened (0024), and the search SQL still refuses
  non-approved and deleted documents on its own.
- **Unchanged:** listing, review, download, deletion, restore and purge
  (`is_listed_for` and the lifecycle rules), authentication and active
  accounts (0023), approval, the `ai.ask` audit event, citations and
  refusals.

This resolves the open point recorded in 0009.

## Consequences

- An approved document with no access rules is retrievable by the Super
  Admin once it is indexed (and, with Gemini, its text is sent to the
  provider at indexing, 0025). Documents must still be reviewed before
  indexing is enabled.
- A deny aimed at the Super Admin has no effect on their Copilot, as it has
  none on their listing and download rights. Information the CEO must not
  see cannot be protected by access rules; it must not be uploaded.
- Pending: whether the audit should record which documents a Super Admin
  answer drew on (today `ai.ask` records no document ids for any role).

## Alternatives considered

- **Rules-based retrieval for the Super Admin too:** least privilege, but
  contradicts the business role of the CEO, who can already list and
  download every document.
- **Keeping the implicit behaviour through the listing rule:** same result
  today, but a later change to listing would silently change retrieval.
- **Honouring explicit denies aimed at the Super Admin:** offers no real
  protection while listing and download ignore them.
