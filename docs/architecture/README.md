# Architecture

Where NexaKnow's architecture is described, decided and still open.

## Sources, in order of authority

1. [Master Product Specification](../product/master-product-specification.md):
   product and approved system requirements (AGENTS.md, section 19).
2. [Decision records](../decisions/README.md) (`docs/decisions/`):
   decisions already made, with their status and rationale. Format and
   status values are defined in that README.
3. [Future decisions](FUTURE_DECISIONS.md): open questions that still need
   evaluation. Nothing there is approved.

The [Final Project Report](../product/capstone-final-report.md) is
historical context only.

## In this directory

- [architecture-overview.md](architecture-overview.md): overview (a stub,
  not yet written).
- [FUTURE_DECISIONS.md](FUTURE_DECISIONS.md): the backlog of decisions to
  evaluate.

## Decision records by area

| Area | Records |
|---|---|
| Foundation and tooling | 0001 tests, 0002 database access, 0004 local database |
| Identity and access | 0003, 0005, 0006 Clerk, 0007 provisioning, 0015, 0018, 0021 user administration, 0023 offboarding |
| Audit | 0008 audit events, 0019 audit log read |
| Documents | 0009 access policy, 0010 lifecycle, 0011 upload scanning, 0012 storage and encryption, 0013, 0014, 0016, 0017, 0020 deletion |
| Knowledge, RAG and Copilot | 0022 ingestion and Copilot, 0024 conversation history, 0025 AI providers, 0026 (superseded), 0027 Super Admin retrieval, 0028 single answering path, 0029 and 0030 revocation and history |
| Containers and CI security | [0031 container image security](../decisions/0031-container-image-security-patches.md) |

Hosting, infrastructure and deployment (AWS, Terraform, Docker Compose,
monitoring, backups) have no decision records yet; they are described in
[`deploy/README.md`](../../deploy/README.md), `infra/terraform/` and
`docs/learning/`, and the open questions are in
[FUTURE_DECISIONS.md](FUTURE_DECISIONS.md).
