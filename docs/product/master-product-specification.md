SECURE ENTERPRISE AI COPILOT

Master Product Specification — Architecture-Aligned

Architecture, Product, Security, AI/RAG, DevOps and Software Factory — Decisions 1–170

ICT312 Capstone Project 1 • Master Product / MVP / Future-State Specification

Document Status

Important source note: The Final Project Report establishes the project's purpose, scope, functional requirements, non-functional requirements, architecture, technology choices and prototype direction. The later numbered decisions extend those foundations into an implementation-ready Master Product. Where the exact wording of Decisions 1–22 was not recoverable from the available project context, this document records only the supported foundational decision and does not invent question wording.

1. Executive Summary

The Secure Enterprise AI Copilot is a secure web-based enterprise knowledge assistant. Its core purpose is to reduce the time employees spend manually searching, reading and comparing internal documents. It uses Retrieval-Augmented Generation (RAG) so AI responses are grounded in approved enterprise documents, while authentication, role-based access control (RBAC), document-level permissions and audit logging protect access.

The product is not intended to replace ERP/CRM systems, make unrestricted autonomous decisions, or use the public Internet as a source for enterprise answers. The Copilot helps an authorized user understand information they are already allowed to access.

The Master Product is deliberately broader than the MVP. The architecture is designed so advanced capabilities such as configurable sensitive-data policies, provider fallback, background analysis, richer observability and future private/on-premise AI can be added without redesigning the core system.

2. Product Purpose, Scope and Boundaries

2.1 Problem

Enterprise knowledge is distributed across policies, procedures, reports, technical documents and business records.

Traditional keyword search often requires users to know the exact terms and can return incomplete or irrelevant results.

Manual document review is time-consuming.

General-purpose/public AI is not appropriate for protected enterprise information without enterprise authorization, auditability and governance.

2.2 Core Product Outcome

The Copilot should let an authorized employee ask a natural-language question, find the relevant enterprise information, understand it quickly, inspect the exact sources, compare documents, and generate useful reports without manually reviewing every page.

2.3 Explicit Boundaries

No unrestricted public Internet knowledge for factual enterprise answers.

The LLM never decides whether a user has permission to access information.

The system does not replace ERP/CRM systems.

The system does not expose restricted documents merely because they contain relevant keywords.

The system does not automatically make high-impact business decisions on behalf of users.

3. Master Product vs MVP vs Future

The team should not interpret every Master Product capability as an MVP requirement. The architecture should be capable of growing into the Master Product while the MVP remains manageable.

4. Users, Roles and Authorization

RBAC (Role-Based Access Control) means permissions are associated with roles, but in this product role alone does not determine which data a user may see. Data access is governed by role, department, specific-user permissions and document/section policies.

5. Access Control Model

Document access is enforced by the backend.

Roles provide capabilities; access policies determine data visibility.

Whole-document access grants access to all sections.

Section-specific access grants only selected sections.

Policies can target roles, departments, specific users and specific sections.

Explicit deny overrides broader permission.

Restricted documents are not listed or returned in search results.

Permission filtering happens before RAG retrieval.

The LLM receives only authorized context.

Department changes remove department-derived access automatically.

Cross-department explicit individual access becomes inactive and creates an administrative review/alert.

Offboarding disables the account, revokes sessions/tokens immediately, retains audit history and does not delete enterprise documents.

Documents remain available after an uploader leaves; responsibility is reassigned to the appropriate administrator.

6. Document Lifecycle

Uploaders are Super Admins and Managers. Manager uploads enter Pending Approval. Super Admin review is required before the document becomes available to RAG.

Supported uploads: PDF, Word, Excel, PowerPoint, TXT and CSV.

Uploads pass validation, size/type checks, malware scanning and content validation.

Suspicious files are blocked, audited and reported to the responsible party.

Likely duplicates/replacements are detected and suggested.

Replacement deactivates the old version from RAG; historical versions can be retained during configured retention.

New versions inherit the existing access policy automatically.

Deletion is soft-delete first, followed by hard deletion after configured retention.

Manager deletion requests require Super Admin approval.

Document approval is one-time until replacement/deletion.

7. AI and RAG Architecture

Architecture Principles and Boundaries

The approved architecture baseline is a Modular Monolith using Hexagonal Architecture (Ports & Adapters), Clean Architecture / Dependency Inversion principles, and Lightweight Domain-Driven Design (DDD). These are complementary principles, not separate systems.

Modular Monolith

The backend is one deployable application divided into strongly separated business modules: Identity & Access, Documents, Knowledge/RAG, AI Assistant, Audit, Administration, and Shared. Microservices are not required for the MVP because they would add network, deployment, distributed-failure, CI/CD, and operational complexity without a concrete current requirement.

Hexagonal Architecture / Ports & Adapters

Business logic communicates with external systems through ports (interfaces/contracts). Concrete adapters connect those ports to FastAPI, PostgreSQL, pgvector, OpenAI, object storage, authentication, and observability systems. This keeps external technologies replaceable and prevents infrastructure details from controlling business logic.

Clean Architecture / Dependency Inversion

High-level business rules define the contracts they need; lower-level infrastructure implements those contracts. Domain code must not depend directly on FastAPI, ORM libraries, OpenAI SDKs, Sentry, Langfuse, Prometheus clients, or other infrastructure SDKs.

Lightweight DDD

Modules represent meaningful business boundaries rather than technical layers alone. DDD is used selectively to protect business rules and access boundaries without creating unnecessary domain abstractions.

Architecture Boundary Rule

Module Responsibilities

Identity & Access

Authentication, users, roles, departments, permissions, sessions, MFA-related policy, and authorization decisions.

Documents

Document upload, metadata, versions, approval state, access policies, extraction lifecycle, and ownership.

Knowledge / RAG

Chunking, embeddings, hybrid search, permission-aware retrieval, reranking, indexing state, and retrieval policies.

AI Assistant

Chat sessions, question answering, context management, LLM orchestration, response structure, sources, analysis, and report generation.

Audit

Security/accountability records of who performed sensitive actions and when. Audit logging remains distinct from technical observability.

Administration

Global configuration and administrative controls, policy management, usage limits, retention, and system-level administration.

Shared

Only genuinely cross-cutting primitives and utilities. Unrelated business logic must not be placed here simply for convenience.

Do not create a port, domain service, abstraction, module, or infrastructure component unless there is a meaningful dependency, business rule, or concrete engineering requirement for it. The architecture must remain modular and maintainable without becoming over-engineered.

RAG (Retrieval-Augmented Generation) means the system retrieves relevant enterprise content first and gives that authorized content to the language model as context for generating the answer.

Embedding = a numerical representation of content used for similarity search. pgvector is a PostgreSQL extension that stores and searches vector embeddings. Reranking means taking initial search results and reordering them using a more precise relevance model before the final context is selected.

8. RAG Retrieval Flow

Authorized corpus → hybrid retrieval → reranking → relevance/threshold evaluation → context selection → LLM → answer + sources/evidence.

If evidence is sufficient, answer using the authorized sources.

If results are partially relevant, explain that they may not exactly match the query and show the sources without exposing a numeric relevance score.

The user can open a source at the relevant page/section and select multiple sources for further analysis.

If the query is ambiguous, the AI asks a short clarification question to determine what the user actually wants.

Maximum 2–3 clarification questions; then the system proceeds with what it has and presents results where appropriate.

The user can naturally correct the AI's interpretation.

The AI must not fabricate an answer when evidence is insufficient.

When retrieval needs multiple batches, processing occurs internally and the UI shows progress.

9. Chat and Conversation Behaviour

Conversation context is maintained within a conversation.

PostgreSQL stores ChatSession and Messages.

Recent and relevant messages are used for context; older context can be summarized when useful.

Context sent to the model is strictly limited by token/context constraints.

Old conversation content is retrieved only when the user explicitly references it in MVP.

Users can delete conversations; deletion is audited.

If a historical response depends on a source the user can no longer access, the historical content tied to that inaccessible source is hidden when reopened.

AI responses always show sources.

The user may instruct the Copilot how to format or adapt the response.

The Copilot can combine multiple authorized documents.

10. Multi-Document Analysis

Users can select multiple authorized documents for comparison or analysis.

There are configurable limits for document count and resource consumption.

Large selections are processed in internal batches; the user does not manually divide the work.

The UI shows progress and returns a consolidated result.

If one batch fails, retry it; if it still fails, continue with remaining batches and clearly report partial completion.

Users can cancel long-running analyses.

Completed batches can still be shown after cancellation.

A cancelled/failed analysis can resume from the last completed batch rather than reprocessing everything.

Short operations run synchronously; longer operations use background jobs.

11. Document Comparison and Reports

The Copilot can compare multiple authorized documents.

Comparison output: AI summary + highlighted differences + links to exact source sections.

Reports are generated from authorized content.

MVP output formats: Word, Excel and PDF.

Some report types can be generated directly; others use preview + confirmation.

Generated files are temporary/session outputs, downloadable but not permanently stored as enterprise documents and are not added to RAG.

Generated artifacts always include Sources/References.

Report generation is audited.

12. Sensitive Data and PII

PII (Personally Identifiable Information) is information that can identify a person directly or indirectly, such as a name, email address, phone number, address, date of birth, identifier or person-linked financial/employment information.

The product does not assume that PII is inherently forbidden. An authorized user may need to review a document containing PII as part of legitimate enterprise work.

13. Security Architecture

Use Clerk for authentication; authorization remains in the backend application.

MFA is mandatory for Super Admin and optional for Manager/Employee.

Never expose API keys or server secrets in the frontend.

All security-sensitive operations are validated server-side.

Validate and sanitize all backend inputs.

Protect against SQL injection, command injection and XSS.

Uploaded files require type/size validation and malware scanning.

Use parameterized database queries.

Database is private and access-controlled.

Never trust client-provided authorization or identity claims without server validation.

Use least privilege throughout the system.

Rate-limit critical endpoints and expensive operations.

Protect against prompt injection by separating instructions from retrieved content and validating/sanitizing document inputs.

Security failures must not expose sensitive technical details.

Monthly security audit is required.

Run npm audit and commit the package lockfile.

Review production frontend bundles for keys, secrets, tokens, internal URLs, feature flags and development artifacts.

Remove unused/debug/test endpoints and mock configuration from production.

14. Encryption, Secrets and Network

KMS (Key Management Service) manages encryption keys. It is different from API keys or application secrets. WAF (Web Application Firewall) filters malicious or unwanted web traffic. DDoS (Distributed Denial of Service) protection reduces the impact of attempts to overwhelm the service with traffic.

15. File Security Pipeline

Upload → file validation → size/type checks → malware scan → content validation → approval → processing.

Malware scanning uses a specialized provider behind an abstraction; the project does not build its own antivirus.

Suspicious files are automatically blocked, audited and reported.

Only approved content enters extraction/RAG processing.

16. Audit Logging

Audit Logs record security, access, administrative, document and AI-related events. AI query logs store metadata rather than duplicating full question/answer content; full chat lives in ChatSession/Messages.

Login/logout and failed login

User creation/disablement

Role and department changes

Permission/access-policy changes

Document upload/approval/rejection/replacement/deletion

Unauthorized access attempts

AI query metadata

Report generation

Conversation deletion

Security/configuration changes

Sensitive-data policy changes and versions

Default audit retention: 3 years, configurable by Super Admin.

17. Observability

These tools are complementary. OpenTelemetry is the instrumentation/trace layer; Langfuse focuses on AI/RAG; Sentry focuses on application errors; Prometheus stores metrics; Grafana visualizes metrics.

18. AI Resource and Cost Controls

AI usage is always subject to resource/token limits.

Users see a simple usage indicator; technical token/cost details are available to administrators/observability.

Super Admin can filter AI usage by date, user, department and operation.

Limits exist per user, globally, and for expensive operations.

If a request exceeds a resource limit, the system optimizes/reduces scope where possible; once the limit is reached, the operation stops.

The UI explains when an operation stops because it reached a resource limit.

Rate limiting applies across authentication, API, AI, uploads, processing, reports, exports, admin operations and background jobs.

Provider rate limits trigger controlled retries with backoff and observability events.

The MVP should minimize external AI cost aggressively and use free tiers/development credits or local/open-source components where practical; paid usage must never be uncontrolled.

19. AI Reliability

AI provider is accessed through an abstraction layer.

Transient provider failures use limited retries.

Timeouts are enforced; timed-out requests can be retried.

Failed requests expose a safe error + Retry action and are recorded in observability.

The Master Product supports a configurable fallback provider/model, but the MVP can start with retries only.

RAG retrieval can retry with another retrieval strategy; if evidence remains insufficient, the system informs the user rather than hallucinating.

Provider rate-limit errors use backoff/retry and are recorded.

20. Background Jobs and Concurrency

Short operations can execute synchronously; long analyses use background jobs.

Closing the browser does not cancel an active background analysis.

Jobs share infrastructure resources but never share user data, context, permissions or results.

Each job has resource limits so one job cannot exhaust the system.

Job failures retry; completed work is preserved; failed work can resume from the last completed batch.

Background-job completion updates the chat and generates an in-app notification.

Failures are recorded in application logs and the relevant observability systems.

21. API Architecture

All APIs use a standardized error response structure.

User-facing error messages are safe and understandable.

Technical details are logged/observed internally rather than exposed to users.

API versioning is used when breaking changes require it; APIs are not unnecessarily versioned from day one.

Backend authorization is required on every protected operation.

API responses should expose only the minimum required data.

22. Frontend Architecture

The frontend remains feature-based and modular. Business rules and security decisions stay out of UI components.

React + TypeScript.

Feature modules: auth, chat, documents, users, permissions, audit and reports.

Shared components and services.

Strict TypeScript.

Simple, consistent UI patterns.

Global contextual Help (?) across the product: explains UI elements, system functions and workflows in simple language tailored to Super Admin, Manager or Employee.

The Help system should be available contextually without exposing permissions/features the current role cannot use.

23. Backend Architecture

The backend uses FastAPI/Python and a layered/modular structure.

Domain layer: entities, value objects, domain services and exceptions.

Application layer: use cases, ports and DTOs.

Adapters: inbound API and outbound persistence/AI/RAG/authentication/observability.

Infrastructure: database, configuration and dependency wiring.

main.py as application entry point.

Security-critical business logic remains server-side.

24. Data Model

Core entities established by the project include Users, Roles, Role_Permissions, Documents, Document_Categories, Document_Chunks, Chat_Sessions, Messages, Message_Sources and Audit_Logs. The Master Product also requires support for departments, access policies, document versions, processing jobs, reports, usage limits and sensitive-data policies.

The current product decision is not to persist exact message-to-source links as a permanent dependency; sources may be reconstructed when reopening conversations, subject to current permissions.

25. Infrastructure and AWS

AWS is the primary cloud platform.

Docker is the packaging/deployment unit.

MVP uses a simple AWS architecture; Kubernetes is future-ready rather than mandatory for MVP.

PostgreSQL is private and protected by network/security controls.

The repository remains modular even when infrastructure is simple.

Future multi-company support should be easy to introduce, but no Company/multi-tenancy model is added in MVP.

26. Environments and Deployment

Three environments are defined: Development → Test/Staging → Production.

Every change starts in its own branch.

CI/CD validates changes before merge.

Staging is used for realistic validation before production.

The promotion path depends on change risk.

High-risk changes require full review and staging validation before production.

27. Git, PR and Review Rules

Branch naming: feature/, fix/, security/, refactor/, docs/*.

No direct pushes to main.

Every feature/significant change uses its own branch.

At least one other developer approval is required before merge.

All required CI/CD checks must pass.

Database migrations are code and require testing/review/approval.

Production-safe migrations may auto-run; potentially destructive migrations require manual approval.

Greptile is an additional AI code-review/quality gate and does not replace human review or CI/CD.

28. Software Factory

The engineering workflow is based on Isolate → Build → Prove → Ship.

Detailed Software Factory Flow

Requirement → Claude Code → feature branch/worktree → implement → tests and evidence → pull request → Greptile review → fix findings → CI passes → merge.

Claude Code must follow the approved architecture, AGENTS.md, repository rules, and relevant engineering skills. It must not invent or silently change architectural decisions.

Dependency Rule

Domain code contains business rules and remains independent of frameworks and infrastructure. Application code coordinates use cases and defines ports. Adapters translate between application/domain contracts and external systems. Infrastructure provides configuration, wiring, persistence, deployment, and external service implementations.

Skills provide repeatable workflows such as new-feature, code-structure, testing, evidence/before-after, greploop, security-review, RBAC-review, RAG-review, observability-review, and audit-log-review.

The high-level Isolate → Build → Prove → Ship lifecycle remains the project-level mental model; the detailed flow above describes how work moves safely through that lifecycle.

Every change follows the same Build → Prove → Ship principle. High-risk changes receive deeper validation rather than bypassing the process.

Greptile is treated as a quality gate based on whether the defined goal/requirements are satisfied. The system must not assume a universal numeric 5/5 score unless the actual Greptile setup provides such a mechanism.

29. High-Risk Changes

Security controls

Database migrations

Infrastructure/deployment changes

Authentication

RBAC/authorization

Permission policies

RAG retrieval/permission filtering

AI prompts/model/provider behaviour

Encryption, secrets and KMS configuration

CI/CD configuration

A failed high-risk validation returns the change to Build. It cannot proceed to Ship while required gates are failing.

30. Testing Strategy

Backend unit tests for domain and use cases.

Integration tests for PostgreSQL/pgvector, RAG and APIs.

Authorization/security tests.

Frontend component/feature tests.

End-to-end tests for critical flows.

RAG/AI evaluation tests for grounding, source correctness, refusal/insufficient-evidence behaviour and permission enforcement.

Migration tests.

Production build/security audit.

31. Backup, Recovery and Disaster Recovery

PostgreSQL backups are automatic with retention and periodic restore tests.

RPO (Recovery Point Objective) = maximum acceptable amount of data loss measured in time. RTO (Recovery Time Objective) = maximum acceptable time to restore service. RPO/RTO values must be defined for the MVP and validated through recovery tests.

Test database restoration periodically.

Test server/container loss.

Test backup restoration.

Test application recovery.

Run broader Disaster Recovery exercises, not only database restore tests.

32. Document and Data Retention

Audit logs: 3-year default, configurable.

Old document versions: retained as inactive historical versions during configured retention.

Soft-deleted documents: unavailable to users/RAG immediately; hard delete after retention.

Generated reports: temporary/session outputs, not enterprise documents.

Chat history persists in PostgreSQL until user deletion or applicable retention policy.

33. Error Handling and Edge Cases

Insufficient RAG evidence: do not fabricate.

Ambiguous query: ask clarification, up to 2–3 questions.

Partial retrieval: show potentially relevant sources with a clear qualification.

Batch failure: retry, then continue with remaining batches and report partial completion.

User cancellation: preserve completed batches and mark the result partial.

Provider failure: retry; show safe error and Retry action; record observability event.

Rate limit: backoff/retry and record metrics.

Permission loss: hide inaccessible historical content.

Malicious upload: block and audit.

Unauthorized access: deny and audit; Manager out-of-scope access also alerts Super Admin.

API errors: standardized response format.

34. Full Technology Stack

35. Repository Structure

secure-ai-copilot/

├── frontend/

│ ├── src/

│ │ ├── components/

│ │ ├── pages/

│ │ ├── features/

│ │ │ ├── auth/

│ │ │ ├── chat/

│ │ │ ├── documents/

│ │ │ ├── users/

│ │ │ ├── permissions/

│ │ │ ├── audit/

│ │ │ └── reports/

│ │ ├── services/

│ │ └── ...

├── backend/

│ ├── app/

│ │ ├── domain/

│ │ │ ├── entities/

│ │ │ ├── value_objects/

│ │ │ ├── services/

│ │ │ └── exceptions/

│ │ ├── application/

│ │ │ ├── use_cases/

│ │ │ ├── ports/

│ │ │ └── dto/

│ │ ├── adapters/

│ │ │ ├── inbound/api/

│ │ │ └── outbound/

│ │ │ ├── persistence/

│ │ │ ├── ai/

│ │ │ ├── rag/

│ │ │ ├── authentication/

│ │ │ └── observability/

│ │ ├── infrastructure/

│ │ │ ├── database/

│ │ │ ├── config/

│ │ │ └── dependencies/

│ │ └── main.py

│ └── tests/

├── docs/

│ ├── architecture/

│ ├── security/

│ ├── rag/

│ ├── observability/

│ └── api/

├── infrastructure/

│ ├── docker/

│ ├── kubernetes/

│ └── monitoring/

├── .claude/

│ └── skills/

├── .github/

│ └── workflows/

├── AGENTS.md

├── README.md

└── ...

36. Engineering Principles for AGENTS.md

Prefer modular, maintainable solutions with low blast radius.

Do not over-engineer the MVP.

Security-critical controls belong in the backend.

Never trust the frontend for authorization.

Keep provider integrations behind abstractions where future replacement is realistic.

Write tests for security and permission boundaries.

Keep AI/RAG logic observable.

Do not leak secrets or sensitive information into logs.

Do not expose internal implementation details through API errors.

Use small, reviewable changes and isolated branches.

Every change passes Build → Prove → Ship.

High-risk changes receive deeper validation.

Document important architectural decisions.

Global contextual Help must make the UI understandable for each role.

Architecture Guide Alignment Note

This Master Product Specification incorporates the architecture and Software Factory baseline defined in the Architecture & Software Factory — Study and Design Guide. The guide explains how the approved product requirements are implemented and maintained; this document remains the product and decision source of truth.

37. Master Decision Register — 1–170

The register below preserves the decision numbering. Decisions 1–22 are recorded as foundational decisions supported by the project report and prior project context; their exact original question wording was not recoverable in the current retrieval context, so it is intentionally not fabricated.

38. Open / DevOps-Owned Decisions

Exact AWS service topology can be finalized during infrastructure setup while preserving the architecture principles.

Exact queue/background-job technology can be selected during implementation; the product contract is asynchronous long-running processing with resumability and resource limits.

Exact malware-scanning provider remains a provider choice behind an abstraction.

Exact reranker provider/model remains an implementation choice behind the reranker abstraction.

Exact OpenAI model versions must be selected based on current availability/cost when implementation begins.

Exact RPO/RTO values must be agreed before production-like deployment.

Exact sensitive-data classification taxonomy and critical-policy approval matrix should be configured during product/security setup.

Exact Greptile integration/gates must be based on the actual Greptile capabilities available to the team.

39. Glossary

40. Final Product Principle

The Secure Enterprise AI Copilot should feel simple to the user even though the system underneath is secure and sophisticated. The user experience is: ask → clarify if needed → retrieve authorized information → answer with sources → compare/analyze/report when requested. Complexity belongs behind the interface: authorization, RAG filtering, observability, retries, batching, resource controls, security checks and the Software Factory.

The implementation should now move from specification to foundation: repository validation, Software Factory/skills, AGENTS.md, CI/CD gates, core domain/data model, authentication/authorization, document pipeline, RAG, chat, reports and observability.

Item

Value

Purpose

Single source of truth for the product and engineering team

Primary source

ICT312 Final Project Report — Secure Enterprise AI Copilot

Decision register

Decisions 1–170

Target architecture

Complete Master Product

MVP principle

Implement the smallest useful secure product; advanced capabilities can be staged

Engineering principle

Modular, maintainable, secure, observable, low blast radius; avoid unnecessary over-engineering

Classification

Meaning

Master Product

The complete intended product architecture and behaviour defined by the decisions in this document.

MVP

The smallest secure implementation that demonstrates the core product value and can be built/tested by the capstone team.

Future

A capability supported by the architecture but not required for the first functional release.

DevOps decision

An implementation/detail decision to be finalized while setting up delivery infrastructure, without changing the product contract.

Role

Primary capabilities

Super Admin

Manage users, roles, departments, permissions, access policies, documents, RAG/security configuration, audit logs and global settings. MFA mandatory.

Manager

Manage Employees within permitted scope; upload documents; propose access policies; manage in-scope document access; cannot promote Employees to Manager or alter another department.

Employee

Ask the Copilot, search/access authorized content, review sources, compare documents, generate permitted reports; no user/role/access administration.

Stage

Behaviour

Pending Approval

Uploaded document awaiting Super Admin decision.

Approved

Security/permission checks passed; processing may begin.

Processing

Extraction → structure preservation → chunking → embeddings → permission-aware indexing.

Indexed

Content is available in the RAG knowledge base.

Available

Authorized users can use the content through the Copilot.

Processing Failed

User receives a safe explanation; technical details go to logs/observability.

Layer

Decision

AI provider

Provider abstraction; OpenAI is the initial provider/model; future providers, including private/on-premise models, can be added.

Embedding provider

Provider abstraction; OpenAI initial.

Vector store

PostgreSQL + pgvector.

Retrieval

Hybrid search: semantic/vector search + PostgreSQL keyword/full-text search.

Reranking

Use reranking after initial retrieval; reranker is behind a small abstraction.

Permissions

Filter the authorized corpus before retrieval.

Context

LLM receives only authorized enterprise Knowledge Base context; no Internet/general knowledge for factual enterprise answers.

Response

Answer + Sources + Evidence/Confidence.

Decision

Requirement

Detection

Detect/classify sensitive information while allowing normal workflow unless a policy says otherwise.

Policy

Super Admin configures policies by sensitive-data type.

Controls

Policies can control detection, AI responses, report generation and RAG indexing.

Authority

Only Super Admin can modify sensitive-data policies.

Policy changes

Apply to future operations; do not retroactively alter already generated content.

Indexed content

Some policy changes may apply immediately; others may require reprocessing/reindexing.

AI response handling

Configurable: allow, exclude, redact or block.

User disclosure

Configurable by Super Admin.

Audit

All policy changes are audited.

Review

Policy review frequency and responsible reviewers are configurable.

Versioning

Full policy version history is retained.

Approval

Critical policy changes require additional approval; what is critical is configurable.

Area

Decision

Transport

TLS/HTTPS.

At rest

Encrypt PostgreSQL, storage and backups.

Original documents

Application-level encryption in addition to storage encryption/KMS.

Embeddings

Database encryption-at-rest + access controls; no per-vector application encryption because it would interfere with similarity search.

Key management

Abstraction with AWS KMS initially.

Secret rotation

Automatic where supported; otherwise controlled/manual with defined expiry/review.

Network

AWS private-by-default architecture; least-privilege security groups; database not public.

WAF

AWS WAF from MVP.

DDoS

Native AWS protections and architecture from MVP.

Tool

Primary purpose

OpenTelemetry

Standard instrumentation and distributed traces across frontend/backend/database/RAG/AI.

Langfuse

AI/RAG observability: prompts, responses, retrieval, chunks, model, tokens, cost, latency and evaluations.

Sentry

Application errors and performance monitoring.

Prometheus

Metrics such as requests, latency, errors, resource usage, DB connections and custom metrics.

Grafana

Dashboards and visualization for metrics/observability.

Phase

Purpose

Isolate

Create an isolated branch/work unit with a clear change goal.

Build

Implement the change and its tests.

Prove

Run automated tests, security/quality checks, Greptile review and staging validation as required.

Ship

Merge/deploy only after the required gates are satisfied.

Technology

Purpose

React

Web UI.

TypeScript

Typed frontend development.

FastAPI

Python backend/API framework.

Python

Backend/domain/RAG orchestration.

PostgreSQL

Primary relational database.

pgvector

Vector similarity search inside PostgreSQL.

OpenAI API

Initial LLM and embedding provider.

Clerk

Authentication.

Docker

Application packaging/deployment.

AWS

Primary cloud platform.

AWS KMS

Encryption key management.

AWS WAF

Web traffic protection.

OpenTelemetry

Tracing/instrumentation.

Langfuse

AI/RAG observability.

Sentry

Application errors/performance.

Prometheus

Metrics.

Grafana

Metrics dashboards.

Greptile

AI-assisted code review/quality gate.

GitHub Actions

CI/CD automation.

Decision

Question/Area

Selected decision

Notes

1–22

Foundational product/architecture decisions

Enterprise AI Copilot using AI + RAG + vector database; secure authentication/RBAC; enterprise document retrieval; document search/questions; insights and report generation; audit logging; React/TypeScript frontend; FastAPI/Python backend; PostgreSQL/pgvector; OpenAI API; Docker; login → document access/upload → processing/vectors → natural-language question → RAG → AI answer → reports → audit logging.

Supported by Final Project Report and recovered project context.

#

Area

Selected answer / requirement

23

Unauthorized Employee AI query

B — Explicit permission denial without revealing restricted details.

24

Access requests

No in-product access-request feature; user contacts Manager/Admin externally.

25

Manager out-of-scope access

C — Access Denied + Audit Log + Super Admin alert.

26

Employee unauthorized attempt

B — Audit Log; no alert.

27

Section access

B — Show only authorized sections; hide restricted sections.

28

Full document access

B — Full document access permits all sections.

29

Section permissions

View only; no document-content editing.

30

Report generation

Included in MVP.

31

Report formats

Word + Excel + PDF.

32

Report behaviour

Depends on report type; direct generation or preview + confirm.

33

Uploaders

Super Admin + Manager; Manager uploads require Super Admin approval.

34

Manager proposed access

Super Admin can modify before approval.

35

Approved document pipeline

Extraction → Chunking → Embeddings → Permission-aware indexing → RAG Knowledge Base.

36

Supported file types

PDF, Word, Excel, PowerPoint, TXT, CSV.

37

Replacement

Detect replacement; old active version leaves RAG; replacement audited; keep both if chosen.

38

Duplicate detection

Detect likely duplicate/replacement and suggest it.

39

Document status

Pending Approval → Approved → Processing → Indexed → Available; Processing Failed.

40

Processing failure

Safe user message; technical detail in logs/observability.

41

Processing progress

Show Extracting → Chunking → Embeddings → Indexing → Available.

42

Sources

Every AI answer shows sources.

43

Source navigation

Clickable document/page/section, respecting permissions.

44

Insufficient evidence

State insufficient enterprise information; no hallucinated/general answer.

45

Relevance threshold

Below threshold: no factual answer; partial results may be shown as qualified sources.

46

Conflicting sources

Explain differences and cite sources; do not arbitrarily choose.

47

Conversation context

Maintain context within a conversation.

48

Conversation persistence

ChatSession + Messages in PostgreSQL; history available.

49

Conversation deletion

User can delete; deletion audited.

50

Multi-document answer

Combine multiple authorized documents and cite each.

51

AI provider

C — Provider abstraction; OpenAI initial.

52

Embeddings

B — Embedding-provider abstraction; OpenAI initial.

53

Vector store

A — PostgreSQL + pgvector.

54

Authentication

A — Clerk authentication + backend RBAC/authorization.

55

MFA

A — Mandatory Super Admin; optional Manager/Employee.

56

Audit logs

Comprehensive security/access/document/AI/admin events.

57

Audit retention

B — Configurable; 3-year default.

58

AI query audit

B — Metadata in audit; full chat in ChatSession/Messages.

59

Message-source persistence

B — Do not persist exact source/chunk links per message; reconstruct when reopened.

60

Historical inaccessible source

C — Hide historical response/conversation content tied to inaccessible source.

61

Generated artifacts storage

B — Temporary/session output; not permanent enterprise documents/RAG.

62

Report references

Always include Sources/References.

63

Extraction structure

Preserve headings, sections, pages, tables, metadata and origin/position when possible.

64

Deletion request

Manager may request; Super Admin approval required.

65

Deleted documents

C — Soft delete immediately; hard delete after retention.

66

Replaced versions

A — Keep inactive historical version during retention; never RAG.

67

Version policy

New version inherits access policy.

68

Approval expiry

Approval remains until replacement/deletion; no periodic expiry.

69

Retrieval

A — Hybrid search: vector + keyword/full-text.

70

Reranking

Use reranking after retrieval.

71

Reranker

A — Small abstraction for provider/model replacement.

72

Chunk selection

Dynamic based on relevance and token/context limits.

73

Permission filtering

Before retrieval.

74

LLM knowledge boundary

Only authorized enterprise Knowledge Base context; no Internet/general knowledge for factual enterprise answers.

75

Response structure

Answer + Sources + Evidence/Confidence.

76

User confidence

C — No numeric/high-medium-low label; use internal threshold and evidence/sources.

77

Chat memory

C — Limited recent messages + Knowledge Base.

78

Context limit

Dynamic token/context window; keep small for cost/latency.

79

Old conversation retrieval

C — Only when explicitly referenced; no automatic full-history embeddings in MVP.

80

AI cost controls

Token/context limits, document size limits, request limits, resource protection, usage/cost metrics.

81

Rate limiting

A — Everywhere appropriate: user/IP/global/department/operation.

82

Prompt injection

A — Mandatory MVP; validate/sanitize docs, separate instructions from retrieved content, output controls.

83

MVP tenancy

Single company.

84

Company model

Do not add multi-tenancy Company model in MVP.

85

Cloud

AWS + Docker.

86

Infrastructure complexity

Simple AWS MVP; modular repo; Kubernetes future-ready only.

87

Repository

Retain modular monorepo architecture.

88

Frontend architecture

Feature-based modular React/TypeScript; strict TS; business logic out of UI.

89

Testing

Unit + integration + authorization/security + frontend + E2E.

90

CI/CD

PR pipeline plus extended DevOps pipeline through test/staging and production validation.

91

Branching

Each feature/significant change gets its own branch.

92

Branch naming

feature/, fix/, security/, refactor/, docs/*.

93

Merge gate

At least one other developer approval + required CI checks.

94

Main protection

No direct pushes; PR + review + CI/CD; Greptile complements review.

95

Merge authority

Super Admin / Project Lead after requirements are met.

96

Migrations

Database migrations are code and require test/review/approval.

97

Production migrations

C — Safe migrations may auto-run; destructive migrations require manual approval.

98

Backups

Automatic PostgreSQL backups + retention + periodic restore tests.

99

RPO/RTO

Define from MVP.

100

DR

Periodic Disaster Recovery tests beyond DB restore.

101

Encryption

C — TLS, at-rest encryption, secrets, application encryption for especially sensitive data, KMS, safe logs.

102

KMS

C — Key-management abstraction; AWS KMS initial.

103

Secret rotation

A — Automatic where supported; otherwise controlled/manual.

104

Network

Private-by-default AWS; least privilege.

105

WAF

AWS WAF from MVP.

106

DDoS

AWS-native protection from MVP.

107

Upload security

Validation → size/type → malware scan → content validation → approval → processing.

108

Malicious file

Block automatically, audit and notify.

109

Malware scanner

A — Specialized provider behind abstraction.

110

Original document encryption

Application-level encryption plus AWS/storage encryption/KMS.

111

Embeddings encryption

A — DB encryption-at-rest/access controls; no per-vector application encryption.

112

PII handling

A — Detection/classification and controls from MVP.

113

Authorized PII

Authorized users may see/use PII in documents.

114

PII in reports

C — Depends on PII type and configurable policy.

115

PII detection action

A — Classify internally; normal workflow continues unless policy says otherwise.

116

Sensitive-data policies

B — Configurable by Super Admin.

117

Sensitive-data controls

D — Policies can control detection, AI responses/reports and RAG indexing.

118

Policy authority

A — Only Super Admin.

119

Policy change timing

C — Future operations; no retroactive modification of generated content.

120

Indexed policy changes

D — Depends on policy; some immediate, some require reprocessing/reindexing.

121

Prohibited sensitive data in AI

D — Policy can block, redact, exclude or allow.

122

Policy disclosure

C — Configurable user-facing disclosure.

123

Policy audit

A — All policy changes audited.

124

Policy review

D — Configurable frequency/responsible reviewers.

125

Policy history

B — Full version history.

126

Policy approval

C — Critical changes require additional approval.

127

Critical definition

D — Configurable classification; initial high-risk categories defined later.

128

AI provider failure

D — Limited retries + configurable fallback provider/model.

129

AI timeout

C — Timeout + limited automatic retry.

130

AI failure after retry

C — Safe error + Retry + observability.

131

AI provider rate limit

C — Backoff/retry + metrics/logging.

132

RAG insufficient evidence

D — Retry retrieval; if still insufficient, inform user.

133

Low-reranker relevance

D — Try another retrieval strategy; if still weak, present qualified partial results.

134

Relevance score UI

B — Do not expose numeric score; use simple language.

135

Partial-result actions

D — Open source + select sources for further Copilot analysis.

136

Ambiguous query

D — AI asks clarifying questions when intent is unclear.

137

Clarification count

C — Maximum 2–3 questions.

138

Clarification context

C — Keep recent/relevant context.

139

Long conversations

D — Summarize older context when useful + strict context limit.

140

Interpretation correction

A — User can naturally correct the AI and it re-runs the query.

141

Response instructions

A — User can request format/tone/structure within security constraints.

142

Document comparison

A — Compare multiple authorized documents.

143

Comparison presentation

C — AI summary + highlighted differences + exact source links.

144

Multiple documents

D — Support multiple docs with configurable limits.

145

Too many docs

D — Batch internally, consolidate results, explain limitations.

146

Batch failure

D — Retry failed batch; if still failing, continue and report partial result.

147

Batch UX

C — Internal batches + progress indicator + consolidated final result.

148

Cancel analysis

A — User can cancel a long-running analysis.

149

Cancelled analysis

B — Show completed batch results and mark result partial.

150

Resume analysis

D — Continue from last completed batch.

151

Background jobs

C — Short requests normal; long analyses background.

152

Background completion

C — Update chat + in-app notification.

153

Background failure

D — Retry; preserve completed batches; resume; inform user; log/observe.

154

Browser closes

B — Background analysis continues and result is saved.

155

AI usage limit

C — Always enforce limits and show remaining allowance.

156

Over-cost operation

D — Optimize/reduce where possible; stop when limit is reached.

157

Usage UI

D — Simple indicator for users; technical token/cost details for Admin/observability.

158

Admin AI usage

D — Full usage/limits/errors/rate limits/cost view with filters.

159

Concurrent usage limits

D — Per-user + global + operation-specific limits.

160

Job isolation

B — Share infrastructure resources but never share data/context/results/permissions.

161

Job resource isolation

B — Each job has limits; one cannot exhaust system resources.

162

Environments

B — Development → Test/Staging → Production.

163

Staging promotion

D — Depends on change type/risk.

164

High-risk changes

D — Configurable risk classification; security, DB, infra, auth/RBAC, AI/RAG are initial high-risk classes.

165

High-risk gate

D — Automated tests + security checks + Greptile + human approval + staging + Project Lead/Super Admin approval.

166

High-risk failure

C — Block Ship; return to Build until gates pass.

167

Normal changes

A — Same Build → Prove → Ship cycle; validation depth may vary.

168

Greptile gate

Goal/requirements pass — do not assume a numeric 5/5; use actual Greptile quality mechanism.

169

API errors

A — Standardized API error format.

170

API versioning

A — Version when breaking changes require it.

Term

Definition

AI / LLM

Artificial Intelligence / Large Language Model. The model generates language based on the context supplied to it.

RAG

Retrieval-Augmented Generation. Retrieve approved enterprise information first, then use it as context for the LLM.

RBAC

Role-Based Access Control. Access to functions is associated with user roles.

PII

Personally Identifiable Information. Information that can identify a person directly or indirectly.

Embedding

Numerical representation of content used to find semantically similar content.

Vector store

System for storing/searching embeddings. Here it is PostgreSQL + pgvector.

pgvector

PostgreSQL extension for vector storage and similarity search.

Hybrid search

Combining semantic/vector retrieval with keyword/full-text search.

Reranking

Reordering initial search results using a more precise relevance method.

KMS

Key Management Service. Manages encryption keys; AWS KMS is the initial implementation.

WAF

Web Application Firewall. Filters and controls potentially malicious web traffic.

DDoS

Distributed Denial of Service. Attempt to overwhelm a service with traffic.

MFA

Multi-Factor Authentication. Requires more than one authentication factor.

TLS/HTTPS

Encryption/protection for data travelling between systems.

RPO

Recovery Point Objective: maximum acceptable data loss measured in time.

RTO

Recovery Time Objective: maximum acceptable recovery time.

Observability

Ability to understand system behaviour through logs, metrics, traces and AI-specific telemetry.

OpenTelemetry

Open standard/framework for instrumentation and traces/telemetry.

Langfuse

AI/RAG observability platform for prompts, retrieval, model use, tokens and evaluations.

Sentry

Application error and performance monitoring.

Prometheus

Metrics collection and storage system.

Grafana

Dashboard/visualization system for metrics.

Background job

Task processed asynchronously so the user does not have to keep a request open.

Rate limiting

Restricting request frequency/volume to protect resources and services.

Prompt injection

Attempt to manipulate an AI system through instructions embedded in user input or retrieved content.

Least privilege

Give users/services only the permissions they need.

Soft delete

Mark data as deleted/inactive while retaining it for a defined period before hard deletion.

API

Application Programming Interface; a defined way for software components to communicate.

API versioning

Maintaining separate API contracts when breaking changes are introduced.

CI/CD

Continuous Integration/Continuous Delivery/Deployment; automated build, test and deployment workflow.

Quality gate

Condition that must pass before a change can move to the next engineering stage.

Greptile

AI-assisted code review/quality layer used as part of the Software Factory; it does not replace CI/CD or human review.

Software Factory

Repeatable engineering system for isolating, building, proving and shipping changes.