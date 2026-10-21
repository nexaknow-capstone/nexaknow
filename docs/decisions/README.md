# Decisions

This directory contains important project decisions, architectural
decisions and trade-offs, together with their rationale.

AGENTS.md (Documentation and Architectural Decisions) sets when a record
is needed: consult the relevant records before a significant change, and
record each approved decision in the same PR as the change it governs.

## Files and numbering

- One decision per file: `NNNN-short-title.md`, numbered in order
  (`0001`, `0002`, …). Take the next free number; never reuse or
  renumber one.
- Accepted records are not rewritten. A changed decision gets a new
  record, and the old one's status says what superseded it.

## Format

```markdown
# NNNN. Title

- **Status:** Accepted
- **Date:** YYYY-MM-DD

## Context

Why a decision is needed: the requirement, the specification sections
or decisions involved, and the constraints.

## Decision

What was decided, stated so it can be followed.

## Consequences

What follows from it, including limitations and open questions.

## Alternatives considered

The options rejected and why (when there were real alternatives).
```

## Status values

- **Proposed:** written, not yet approved by the developer.
- **Accepted:** approved; code and later decisions must follow it.
- **Superseded by NNNN:** replaced, in whole or in part, by a later
  record (for example 0005: "Item 1 superseded by 0006").

Open questions stay in a record's Consequences, marked as pending,
until a decision resolves them.

## References

- `decision N` (no leading zeros) is entry N of the Master Product
  Specification's decision register
  (`docs/product/master-product-specification.md`, section 37).
- `NNNN` or `docs/decisions/NNNN` (four digits) is a record in this
  directory.
