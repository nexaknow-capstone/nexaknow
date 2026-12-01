# Future Architecture Decisions

Decisions that still need evaluation. Nothing here is approved: each item
becomes a decision record in `docs/decisions/` only when the developer
approves it (AGENTS.md, section 14). Implemented and approved decisions are
in [`docs/decisions/`](../decisions/README.md).

- **Last reviewed:** 2026-11-29, after the final architecture and security
  audit and ADR 0031.
- **Priority** was suggested by that audit and set by the developer on
  2026-11-29:
  - **High:** Important security, reliability or operational requirement;
    should be addressed before production use or handling sensitive data.
  - **Medium:** Important improvement for maintainability, scalability or
    operational maturity.
  - **Low:** Longer-term improvement that is not currently a critical
    requirement.
- **Status:** Proposed (identified, not yet evaluated), Under Review (being
  evaluated), Accepted (moved to a decision record), Rejected, or Deferred
  (postponed by an existing decision).
- No costs have been estimated; cost notes only say what kind of cost an
  option adds.

## Summary

| ID | Decision | Priority | Status |
|---|---|---|---|
| FD-01 | Application-level encryption and key management | High | Deferred (0012) |
| FD-02 | Mandatory MFA for Super Admin | High | Proposed |
| FD-03 | Gemini data handling and privacy | High | Proposed |
| FD-04 | Embedding model versioning and migration | Medium | Proposed |
| FD-05 | RAG grounding and evaluation | High | Proposed |
| FD-06 | Observability: OpenTelemetry, Langfuse, Sentry | Medium | Proposed |
| FD-07 | Hosting: EC2 with Docker Compose or ECS | Low | Proposed |
| FD-08 | Database: PostgreSQL container or managed RDS | Low | Proposed |
| FD-09 | Backup restoration testing | High | Proposed |
| FD-10 | AWS deployment automation and verification | High | Proposed |
| FD-11 | Audit log integrity | High | Proposed |
| FD-12 | Rate limiting with more than one instance | Medium | Proposed |

---

## FD-01. Application-level encryption and key management

- **Priority:** High · **Status:** Deferred (0012: "deferred to a separate,
  required security milestone")
- **Dependencies:** the production storage adapter (0012, open); FD-09 for
  key and backup recovery.

**Problem.** The specification requires application-level encryption of
original documents in addition to storage encryption, with keys behind an
abstraction and AWS KMS initially (section 14, decisions 102 and 110). 0012
states that the encryption milestone "must land before any deployment that
accepts real documents".

**Current situation.** Documents are stored as plain files by the local
`DocumentStorage` adapter, under random keys. In AWS they sit in a Docker
volume on the EC2 root disk, which is not encrypted
(`infra/terraform/ec2.tf`, marked "KNOWN GAP"). Nightly backups go to S3 with
SSE-S3 (AES256), not KMS. Only test or synthetic documents are allowed
(0012).

**Options to evaluate.**
- Envelope encryption in the storage adapter, with data keys from AWS KMS.
- An S3 storage adapter with SSE-KMS, alone or with application-level
  encryption.
- An encrypted EBS volume for the host (needs a new disk, per `ec2.tf`).
- Key rotation, and how encrypted backups are restored.

**Implications.** Security: protects documents if the disk, a snapshot or a
backup is exposed. Operational: key management, rotation and restore become
part of every recovery. Cost: KMS requests and keys; S3 storage if adopted.

## FD-02. Mandatory MFA for Super Admin

- **Priority:** High · **Status:** Proposed
- **Dependencies:** Clerk configuration (outside the repository).

**Problem.** Specification decision 55 makes MFA mandatory for Super Admin.
A Super Admin can see every document, change roles and read the audit log,
so a stolen password alone gives full access.

**Current situation.** 0006 records that MFA for Super Admin is not enforced
by the backend. Whether Clerk is configured to require it cannot be checked
from the repository.

**Options to evaluate.**
- Require MFA in Clerk's settings only.
- Also check, on the server, that a Super Admin's session was verified with
  a second factor, and refuse otherwise.
- Ask for a fresh second factor before the most sensitive actions.

**Implications.** Security: closes the single-factor path to full access.
Operational: Super Admin onboarding and account recovery need a procedure.
Cost: depends on the Clerk plan's MFA features (not checked).

## FD-03. Gemini data handling and privacy

- **Priority:** High · **Status:** Proposed
- **Dependencies:** none; FD-06 depends on it.

**Problem.** With Gemini, the full text of every indexed document goes to
Google for embeddings, together with each question, its retrieved context
and recent conversation turns (0025). 0025 recorded that on the free tier
"content is used to improve Google's products and may be read by human
reviewers".

**Current situation.** 0025 allows the free tier for synthetic test
documents and questions only. The AWS deployment is configured with
`AI_PROVIDER=gemini` (`deploy/docker-compose.yml`). Which Gemini tier the
deployed key uses has not been confirmed.

**Options to evaluate.**
- A paid Gemini tier, after reviewing its data-use terms.
- OpenAI (the specification's provider, 0022) with its organisation data
  controls.
- Keeping the free tier for synthetic demonstrations only, as 0025 says.
- Data residency requirements, if any apply.

**Implications.** Security and privacy: decides whether enterprise content
may be processed by the provider at all. Operational: changing the embedding
provider requires reindexing every document (0025, FD-04). Cost: paid API
usage for answers and embeddings.

## FD-04. Embedding model versioning and migration

- **Priority:** Medium · **Status:** Proposed
- **Dependencies:** FD-03 (a provider change triggers it).

**Problem.** Vectors from different models are not comparable. OpenAI and
Gemini both produce 1536 dimensions here, so mixing them raises no error;
retrieval silently degrades.

**Current situation.** Neither the chunks nor the index states record which
provider or model produced a vector. 0025 requires a manual reindex of all
documents after a change.

**Options to evaluate.**
- Record provider, model and dimensions with each index state.
- Refuse retrieval, or mark documents for reindexing, when the stored model
  differs from the configured one.
- Reindex everything at once, or keep two indexes during a migration.

**Implications.** Security: none directly. Operational: prevents silent
quality loss after configuration changes. Cost: one embedding call per
chunk for every reindex. Recording the model needs a database migration.

## FD-05. RAG grounding and evaluation

- **Priority:** High · **Status:** Proposed
- **Dependencies:** FD-03 (evaluation runs call the provider).

**Problem.** The grounding checks (0028) look only at numbers, codes, links
and passages copied word for word. A paraphrased fact from a source passes
them, in an uncited sentence or a reply marked as general knowledge. The
Gemini evidence threshold (0.60) is provisional, calibrated on 24 questions
and 3 documents. Topic switches can add the previous topic's chunks (0028,
known limitation).

**Current situation.** No evaluation set or evaluation job exists. Tests
use deterministic test doubles. The specification's model-based reranker is
not implemented (an ordering by evidence is used).

**Options to evaluate.**
- A broader evaluation set (relevant, unrelated, follow-up and topic-switch
  questions, multiple languages), run on demand or in CI with recorded
  results.
- A semantic support check for uncited sentences. It may judge grounding
  only, never authorization.
- A topic-continuity signal (0028).
- A model-based reranker behind the existing port.

**Implications.** Security: reduces paths for unsourced content, including
content steered by instructions inside documents. Operational: evaluation
needs maintenance. Cost: provider calls per evaluation run.

## FD-06. Observability: OpenTelemetry, Langfuse and Sentry

- **Priority:** Medium · **Status:** Proposed
- **Dependencies:** FD-03 for any tool that receives prompts or document
  text.

**Problem.** The specification describes OpenTelemetry for traces, Langfuse
for AI and RAG, Sentry for application errors, and Prometheus and Grafana
for metrics, separate from the audit log.

**Current situation.** None of OpenTelemetry, Langfuse or Sentry is in the
code. The AWS host runs Prometheus, node-exporter, cAdvisor, Loki, Alloy and
Grafana with alerting (`deploy/monitoring/`), which cover host and container
metrics and logs. The application exposes no metrics of its own. Logs carry
ids and error types only.

**Options to evaluate.**
- Sentry, with scrubbing of request data.
- Langfuse for AI traces: it would receive prompts and retrieved document
  text unless configured otherwise.
- OpenTelemetry instrumentation exported to the existing stack.
- Application metrics for Prometheus (question latency, refusals,
  provider errors).

**Implications.** Security and privacy: any tool receiving prompts or
document text is another processor of enterprise data. Operational: faster
diagnosis. Cost: hosted plans or more self-hosted services on the same host.

## FD-07. Hosting: EC2 with Docker Compose or ECS

- **Priority:** Low · **Status:** Proposed
- **Dependencies:** FD-08; FD-12 if more than one instance.

**Problem.** Everything runs on one EC2 host (`infra/terraform/ec2.tf`,
t3.medium) with Docker Compose: database, backend, frontend, ClamAV and
monitoring. The backend runs the indexing worker in the same process, and
its container is limited to 512 MB.

**Current situation.** Single host, no redundancy, manual deployment
through SSM (`deploy-prod.yml`). The specification's expected AWS topology
is left open (section 38).

**Options to evaluate.**
- Keep EC2 and Compose, and harden: separate indexing worker, resource
  limits, host recovery.
- ECS (Fargate or EC2) for the backend, frontend and workers.

**Implications.** Security: task roles and isolation differ between the
options. Operational: availability, deployment and recovery. Cost: depends
on capacity, not estimated.

## FD-08. Database: PostgreSQL container or managed RDS

- **Priority:** Low · **Status:** Proposed
- **Dependencies:** FD-01 for encryption at rest; FD-09.

**Problem.** The database runs in a container on the application host
(`pgvector/pgvector:pg17`), on the unencrypted root disk.

**Current situation.** Nightly `pg_dump` to S3 (`deploy/backup.sh`). The
specification mentions RDS.

**Options to evaluate.**
- Keep the container, with an encrypted volume and tested restores.
- Amazon RDS for PostgreSQL. Check that its pgvector version supports the
  current schema and HNSW index.

**Implications.** Security: managed encryption and patching, network
isolation. Operational: managed backups and point-in-time recovery, or the
current manual approach. Cost: an RDS instance and storage, not estimated.

## FD-09. Backup restoration testing

- **Priority:** High · **Status:** Proposed
- **Dependencies:** none; the purge worker (0020) waits for it.

**Problem.** A backup is only proven by a restore. The purge worker is kept
off in production "until the restore drill" (`main.py`;
`DOCUMENT_PURGE_WORKER_ENABLED=false`), so soft-deleted documents are not
purged after the 30-day retention.

**Current situation.** One drill on 2026-10-15
(`docs/learning/restore-drill.md`) restored the database successfully, but
it was almost empty and pgvector was not yet in use. The drill notes that it
must be repeated with real data. It also found nights without a backup while
the server was stopped. The documents archive and the purge-ledger
reapplication (0020) have not been drill-tested.

**Options to evaluate.**
- A repeated drill covering the database with pgvector, the documents
  archive and the purge-ledger reapplication.
- A schedule (the drill suggests monthly and after schema changes) and who
  runs it.
- Alerting when a nightly backup is missing.

**Implications.** Security: deleted documents eventually leave storage and
backups once purge runs. Operational: confidence in recovery. Cost: a
temporary environment for each drill.

## FD-10. AWS deployment automation and verification

- **Priority:** High · **Status:** Proposed
- **Dependencies:** FD-07.

**Problem.** Deployment is a manual workflow with image tags typed by hand.
After deploying, nothing checks that the intended version is running.

**Current situation.** `deploy-prod.yml` checks that the images exist in
ECR and that the host is online, then runs `start.sh` through SSM. The tag
inputs are written to `image-tags.env` without validation. The committed
`deploy/image-tags.env` is stale and does not show what runs. `/health`
reports no version. There is no staging environment.

**Options to evaluate.**
- Validate the tag inputs.
- A post-deploy check: health, plus the running version reported or
  recorded.
- A staging environment, or a pre-production check, before `prod`.
- Pinning third-party actions (for example `aquasecurity/trivy-action@master`)
  and base images by digest (ADR 0031).

**Implications.** Security: fewer chances to deploy an unintended or
unscanned image. Operational: traceable releases. Cost: a staging
environment, if chosen.

## FD-11. Audit log integrity

- **Priority:** High · **Status:** Proposed
- **Dependencies:** none.

**Problem.** The specification sets a 3-year default audit retention, and
audit records must be trustworthy evidence.

**Current situation.** The `AuditLog` port is append-only (0008), but 0008
lists "database-level protection against updating or deleting audit rows"
and retention as not yet implemented. The application's database user can
change audit rows.

**Options to evaluate.**
- Database grants or a trigger that refuse `UPDATE` and `DELETE` on audit
  events.
- A hash chain so tampering can be detected.
- Periodic export to write-once storage (for example S3 Object Lock).
- Retention enforcement.

**Implications.** Security: protects evidence against someone with
database credentials. Operational: retention and export jobs. Cost:
additional storage.

## FD-12. Rate limiting with more than one instance

- **Priority:** Medium · **Status:** Proposed
- **Dependencies:** FD-07.

**Problem.** Limits are kept in each process's memory
(`shared/infrastructure/rate_limit.py`). They are correct only while one
backend process runs, and reset on restart.

**Current situation.** One backend process. Application-level limits exist
for questions (`AI_QUESTIONS_PER_HOUR`), deletion requests and audit report
exports (10 per hour per Super Admin, ADR 0036). Other endpoints rely on the
AWS WAF rate rule (2,000 requests per 5 minutes per IP). Deferred: with more
than one instance, each counts its own exports, so a Super Admin could
export up to 10 reports per hour per instance.

**Options to evaluate.**
- Keep in-memory limits while there is one instance.
- A shared store (for example PostgreSQL or Redis) when scaling out.
- Per-path WAF rules for expensive endpoints such as uploads.

**Implications.** Security: abuse and cost control for the AI provider.
Operational: one more dependency if a shared store is added. Cost: a cache
service, if chosen.

---

## Other open items recorded elsewhere

Pending items that already have a home in an existing record. They are
listed so they are not lost, not re-decided here.

| Item | Where it is recorded |
|---|---|
| Amendment to specification decisions 42 and 44 (general answers have no sources) | 0026, 0028: pending approval |
| Not found and forbidden distinguishable in the identity API | 0005, item 2: still open |
| Formal acceptance of the deletion lifecycle | 0020: Proposed, though implemented |
| Production storage adapter (for example S3) | 0012: open decision |
| Summarising older context, clarification questions, conversation export | 0024: pending |
| Backend dependency lock file (unpinned dependencies in `pyproject.toml`) | Final audit, 2026-11-29; no record yet |
