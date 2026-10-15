# 0012. Document storage and encryption milestone

- **Status:** Accepted
- **Date:** 2026-10-12

## Context

Original documents require application-level encryption in addition to
storage encryption, with key management behind an abstraction and AWS
KMS initially (section 14, decisions 102 and 110). The AWS topology,
including object storage, is still open (section 38).

## Decision

- Original files are stored through a **`DocumentStorage` port**.
- This slice provides a **local filesystem adapter** for development and
  tests only, writing to a configured, gitignored directory under
  generated keys (never the uploaded filename).
- **Application-level encryption and key management are deferred to a
  separate, required security milestone.**
- **This slice is not approved for real or production-sensitive
  documents.** Only test or synthetic files may be uploaded until the
  encryption milestone is implemented, reviewed and recorded.
- The production storage adapter (for example S3) remains an open
  decision.

## Consequences

- Files written by the local adapter are not encrypted by the
  application.
- The encryption milestone must land before any deployment that accepts
  real documents.
