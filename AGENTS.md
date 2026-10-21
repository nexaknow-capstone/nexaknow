# Secure Enterprise AI Copilot — Agent Instructions

## 1. Project Overview

The Secure Enterprise AI Copilot is a secure web-based enterprise
knowledge assistant.

Its core purpose is to help authorised employees find, understand,
compare and use information contained in enterprise documents.

The system uses Retrieval-Augmented Generation (RAG) to ground AI
responses in approved enterprise knowledge while enforcing
authentication, authorization, document access policies, auditability
and security controls.

The Copilot helps users understand information they are already
authorized to access.

### Product Boundaries

The system must not:

- Use unrestricted public Internet knowledge for factual enterprise
  answers.
- Allow the LLM to determine whether a user has permission to access
  information.
- Expose restricted documents because they are relevant to a query.
- Replace ERP or CRM systems.
- Automatically make high-impact business decisions on behalf of users.

The project is implemented as a secure, modular and maintainable
system and follows the requirements, architecture, security
constraints, AI/RAG behaviour and engineering decisions defined in the
Master Product Specification.


## 2. Source of Truth

The Master Product Specification is the authoritative source for:

- Product purpose and scope.
- Functional requirements.
- Non-functional requirements.
- Architecture.
- Security requirements.
- Authorization and access-control behaviour.
- AI and RAG behaviour.
- Data and document lifecycle requirements.
- Observability and audit requirements.
- DevOps and Software Factory requirements.
- Recorded product and engineering decisions.

The Master Product Specification is stored at
`docs/product/master-product-specification.md`. Consult it when an
implementation decision depends on product or engineering
requirements.

Do not invent requirements that are not supported by the specification.

When an implementation question cannot be resolved from the available
project requirements, identify the uncertainty and ask for clarification
before making a significant product or architectural decision.

Existing code is not automatically considered the intended design.
Code must be evaluated against the approved architecture and product
requirements.

### Final Project Report

`docs/product/capstone-final-report.md` is the academic project context
and evidence source. It records the original project scope,
requirements, use cases, architecture, prototype direction, technology
choices and academic context.

Use it to understand the origin and context of the project. It does not
override the Master Product Specification for current implementation
decisions. Treat it as historical and contextual evidence unless a task
explicitly asks to analyse the report itself.

### Conflicts Between the Specification and the Report

- Do not silently reconcile or rewrite either document.
- For current product and engineering implementation, the Master
  Product Specification takes precedence.
- If a significant contradiction affects architecture, security, data,
  permissions, AI/RAG, infrastructure or product scope, surface it to
  the developer before making a consequential change.


## 3. Agent Operating Principles

Agents must work as engineering collaborators, not as unrestricted
code generators.

Before modifying code:

1. Understand the requested outcome.
2. Inspect the relevant existing implementation.
3. Identify applicable architecture and repository rules.
4. Identify relevant skills.
5. Determine whether the change introduces architectural, security,
   data, AI/RAG or infrastructure implications.
6. Explain important alternatives and trade-offs when they exist.
7. Ask the developer before proceeding when a meaningful decision
   requires human input.

### Incremental Development

Build the system in small, understandable blocks.

Do not implement large unrelated areas of the application in a single
change merely because they are part of the eventual product.

For each meaningful block:

1. Understand.
2. Discuss important decisions.
3. Implement.
4. Test.
5. Review.
6. Produce evidence where required.
7. Document important decisions or learning.
8. Continue to the next block.

### Decision Behaviour

For significant technical decisions, agents should:

- Identify the problem.
- Present reasonable alternatives.
- Explain the relevant trade-offs.
- Recommend an approach based on project requirements.
- Ask the developer for confirmation when the decision materially
  affects architecture, security, data, cost, infrastructure or product
  behaviour.

For small implementation details, agents may make the appropriate
decision directly and briefly explain it when useful.

Agents must never silently change an established architectural or
product decision.


## 4. Software Factory

The project follows the Software Factory lifecycle:

    ISOLATE → BUILD → PROVE → SHIP

### Isolate

Every feature or significant change must have an isolated unit of
work, normally a dedicated Git branch.

Use the repository's feature workflow and the relevant
`new-feature` skill.

### Build

Implement the smallest appropriate change that satisfies the
requirement.

Follow:

- The approved architecture.
- Existing module boundaries.
- Coding guidelines.
- Security requirements.
- Relevant engineering skills.

Do not introduce unnecessary abstractions, frameworks or infrastructure.

### Prove

A change must be supported by appropriate evidence.

Depending on the change, evidence may include:

- Unit tests.
- Integration tests.
- API tests.
- Authorization/security tests.
- Frontend tests.
- End-to-end tests.
- RAG/AI evaluation.
- Build validation.
- Static analysis.
- Security checks.
- Migration tests.
- Before/after evidence for relevant UI changes.
- Greptile review.
- Staging validation for changes requiring it.

### Ship

A change may be merged or deployed only after the required quality
gates have passed.

The standard flow is:

    Requirement
        ↓
    Feature branch / isolated work
        ↓
    Implementation
        ↓
    Tests + evidence
        ↓
    Pull Request
        ↓
    Greptile review
        ↓
    Fix findings
        ↓
    CI/CD checks
        ↓
    Human review
        ↓
    Merge
        ↓
    Deployment when applicable

Greptile is an additional quality gate. It does not replace human
review or CI/CD.

### Bootstrap

Until the Software Factory gates exist, the repository is in
bootstrap. Bootstrap is temporary and applies gate by gate.

- Bootstrap covers only the initial repository foundation and tooling,
  including setting up the gates themselves (CI/CD, Greptile, branch
  protection, staging). Application features are not built under
  bootstrap.
- Isolation still applies: work on a dedicated branch, never push
  directly to `main`, and merge only through a Pull Request.
- A gate may be omitted only while it is not yet available. Replace it
  with the closest available validation, such as local tests, builds,
  linters and security checks, plus developer review.
- The PR approval rule still applies. If approval is not yet enforced
  by GitHub, obtain it manually before merge.
- Security invariants and high-risk change rules apply in full. CI/CD
  and infrastructure setup are high-risk changes.
- Each bootstrap PR states which gates were unavailable and what
  validation replaced them.
- As soon as a gate becomes available, it applies to every later
  change. Bootstrap cannot be used to skip an available gate.


## 5. Architecture Rules

The approved backend architecture is a Modular Monolith using:

- Hexagonal Architecture / Ports and Adapters.
- Clean Architecture / Dependency Inversion.
- Lightweight Domain-Driven Design.

These principles are complementary and must not be treated as separate
architectures.

### Backend Modules

The main business modules are:

- Identity & Access.
- Documents.
- Knowledge / RAG.
- AI Assistant.
- Audit.
- Administration.
- Shared.

Modules represent meaningful business boundaries.

Do not create a new module merely because a new folder is possible.

### Dependency Direction

The architecture follows:

    Domain
       ↑
    Application
       ↑
    Adapters
       ↑
    Infrastructure

Higher-level business rules must not depend directly on lower-level
frameworks or infrastructure implementations.

Domain code must not directly depend on:

- FastAPI.
- ORM libraries.
- OpenAI SDKs.
- Sentry clients.
- Langfuse clients.
- Prometheus clients.
- Other infrastructure-specific SDKs.

Application code defines use cases, contracts and ports.

Adapters translate between application/domain contracts and external
systems.

Infrastructure provides configuration, wiring, persistence,
deployment and concrete external-service implementations.

### Abstraction Rule

Do not create a port, interface, repository, service, abstraction,
module or infrastructure component unless it provides a concrete
architectural, business, testing, security or maintainability benefit.

Prefer simple, explicit solutions over unnecessary abstraction.

Do not over-engineer the MVP.


## 6. Code Quality and Engineering Principles

Write code that is:

- Clean.
- Effective.
- Easy to understand.
- Easy to maintain.
- Consistent with the architecture.
- Appropriately efficient.
- Testable.
- Secure.

Prefer clarity over cleverness.

Prefer straightforward solutions over unnecessary patterns or
abstractions.

Do not optimize prematurely.

Performance and algorithmic complexity should be considered when the
workload makes them relevant, particularly for database operations,
document processing, retrieval, AI workloads and potentially large
datasets.

Correctness, security, clarity and maintainability take priority over
premature optimization.

Avoid:

- Dead code.
- Unnecessary duplication.
- Unnecessary abstractions.
- Clever code that reduces readability.
- Large unrelated changes.
- Silent architectural changes.
- Temporary shortcuts that create avoidable technical debt.

### Comments

Comments should be lightweight and contextual.

They should help a developer understand the code while reading it from
left to right.

Comments should explain:

- Important intent.
- Non-obvious behaviour.
- Business rules.
- Architectural reasons.
- Security-sensitive behaviour.

Do not use comments to teach basic programming syntax line by line.

Detailed explanations of Python, TypeScript, frameworks, architecture,
patterns or other concepts belong in the learning documentation.

Example:

    # receives the authenticated user and returns only documents
    # they are authorized to access
    def get_authorized_documents(user_id: str) -> list[Document]:

The code should remain readable without becoming a tutorial.


## 7. Contextual Learning Mode

Development is also a learning process.

When a relevant concept appears for the first time or is important to
understanding the implementation, explain it in context.

Examples include:

- Type hints.
- OOP.
- Decorators.
- `async` / `await`.
- Dependency injection.
- Pydantic.
- FastAPI dependencies.
- Database transactions.
- Repository patterns.
- Ports and adapters.
- RAG.
- Embeddings.
- Vector search.
- Docker.
- CI/CD.
- AWS services.
- Git workflows.
- Algorithmic complexity.

Do not explain concepts merely because they exist.

Use the following principle:

> Explain a concept when understanding it is necessary to understand,
> modify, evaluate or make a decision about the code.

### Learning Depth

Use three levels when appropriate:

1. Lightweight contextual explanation in or near the code.
2. Short explanation during the development conversation.
3. Detailed explanation in the appropriate learning document.

Learning documentation should use examples from the actual project rather
than becoming a generic programming course.

The goal is to help the developer understand:

- What the code does.
- Why it exists.
- How components connect.
- Why the chosen approach was used.
- What trade-offs were accepted.
- How the implementation can be modified safely.


## 8. Security Invariants

Security is a system property and must not depend on frontend behaviour.

The backend must enforce:

- Authentication.
- Authorization.
- RBAC.
- Document and section access policies.
- Server-side validation.
- Least privilege.
- Safe error handling.
- Auditability.

The frontend must never be treated as the security boundary.

### Access Control

Roles provide capabilities, but role membership alone does not determine
data visibility.

Access may depend on:

- Role.
- Department.
- Specific user.
- Document policy.
- Section policy.

Explicit deny overrides broader access.

Restricted documents must not be listed or returned to unauthorized
users.

Permission filtering must occur before RAG retrieval.

The LLM must receive only authorized context.

The LLM must never make authorization decisions.

### Sensitive Operations

Security-sensitive changes require additional review.

Examples include:

- Authentication.
- Authorization.
- RBAC.
- Permission policies.
- Document access.
- RAG permission filtering.
- File uploads.
- Secrets.
- Encryption.
- KMS.
- Database migrations.
- Infrastructure.
- CI/CD.
- AI prompts and model/provider behaviour.


## 9. AI and RAG Rules

RAG must retrieve authorized enterprise information before generating
enterprise factual answers.

The approved retrieval architecture includes:

- PostgreSQL + pgvector.
- Hybrid vector and keyword/full-text search.
- Reranking behind an appropriate abstraction.
- Permission-aware retrieval.
- Context/token limits.
- Source attribution.

The retrieval flow is conceptually:

    Authorized corpus
        ↓
    Hybrid retrieval
        ↓
    Reranking
        ↓
    Relevance / threshold evaluation
        ↓
    Context selection
        ↓
    LLM
        ↓
    Answer + sources/evidence

The system must not fabricate an answer when sufficient evidence is not
available.

AI responses must provide sources.

Do not expose numeric relevance scores to users.

Clarification should remain concise and limited according to the product
requirements.

Prompt-injection protections are mandatory.

Retrieved content must not automatically become trusted instructions.

AI providers and embedding providers must remain replaceable through
appropriate abstractions where required by the approved architecture.


## 10. Error Handling

Use explicit and appropriate error handling.

Prefer specific exceptions over broad exception handling.

Use `try` / `except` when an operation can fail in a way that the
application can meaningfully handle, translate, recover from, or report.

Do not:

- Swallow exceptions.
- Catch `Exception` without a clear reason.
- Hide failures.
- Return misleading success responses.
- Expose internal stack traces to users.

Separate:

- Domain errors.
- Application errors.
- Infrastructure errors.
- API/HTTP errors.

User-facing errors must be safe and understandable.

Technical details should be available through appropriate logs and
observability mechanisms without exposing secrets or sensitive data.


## 11. Testing and Quality

Testing is part of implementation, not a final step added afterward.

Tests must be selected according to the change.

Use appropriate combinations of:

- Unit tests.
- Integration tests.
- API tests.
- Authorization/security tests.
- Frontend component/feature tests.
- End-to-end tests.
- Database/migration tests.
- RAG/AI evaluation tests.
- Regression tests.

Do not create tests merely to increase test counts or coverage numbers.

Every meaningful test should provide confidence against a realistic
failure mode.

When useful, document:

> What behaviour does this test protect?

Security and authorization behaviour must have explicit tests.

Database migrations are code and require testing and review.


## 12. Git and Collaboration

GitHub is the collaboration platform.

The repository is:

    nexaknow-capstone/nexaknow

Developers work using their personal GitHub accounts with appropriate
organization/repository permissions.

### Branching

Do not push directly to `main`.

Use a dedicated branch for each feature or significant change.

Approved branch prefixes include:

- `feature/*`
- `fix/*`
- `security/*`
- `refactor/*`
- `docs/*`

Keep branches focused and reviewable.

### Pull Requests

Significant changes should be delivered through Pull Requests.

A PR should contain:

- Clear purpose.
- Appropriate tests.
- Evidence where required.
- Relevant documentation.
- Migration information when applicable.
- Security considerations when applicable.

At least one other developer approval is required before merge.

Required CI/CD checks must pass.

Greptile complements, but does not replace, human review.


## 13. Multi-Agent and Multi-Session Development

The project may be developed across multiple Claude Code sessions,
sub-agents and human developers.

All agents share the same repository-level engineering rules.

An agent must not assume that another session's conversational context
is available.

Before working on an unfamiliar area, inspect:

1. `AGENTS.md`.
2. `CLAUDE.md` when present.
3. Relevant skills.
4. Relevant architecture documentation.
5. Relevant decision documentation.
6. Existing implementation.
7. Relevant tests.
8. Current Git state.
9. The task or PR context.

Agents working in different areas must preserve clear boundaries.

Examples of specialist responsibilities may include:

- Backend implementation.
- Frontend implementation.
- Security review.
- RAG review.
- Testing review.
- DevOps / infrastructure.
- Observability.

Specialist agents should review or modify only the scope necessary for
their assigned responsibility.

Do not duplicate work simply by creating additional agents.


## 14. Documentation and Architectural Decisions

Important architectural or engineering decisions must be documented.

Documentation should explain decisions that future developers need in
order to understand or safely modify the system.

Document:

- Architectural decisions.
- Security decisions.
- Important trade-offs.
- Significant implementation constraints.
- Important operational decisions.
- Learning concepts that are relevant to the actual project.

Do not document every trivial implementation detail.

### Decision Records

Decision records live in `docs/decisions/` as `NNNN-short-title.md`,
using the format in `docs/decisions/README.md`.

- Before a significant architectural, security, data, AI/RAG or
  infrastructure change, consult the relevant decision records and the
  Master Product Specification's decision register. Do not contradict an
  Accepted record; propose a new record that supersedes it instead.
- When the developer approves a significant decision, record it in the
  same PR as the change it governs.
- Leave open questions marked as pending; do not resolve them silently.

Learning documentation should evolve alongside meaningful project
milestones rather than being written only after the entire application
is complete.


## 15. High-Risk Changes

High-risk changes require deeper validation and must not bypass the
Software Factory.

High-risk areas include:

- Authentication.
- Authorization.
- RBAC.
- Permission policies.
- RAG retrieval/filtering.
- AI prompts/models/providers.
- Database migrations.
- Encryption.
- Secrets.
- KMS.
- File upload/security processing.
- CI/CD.
- Infrastructure.
- Deployment.

For high-risk changes:

1. Isolate the change.
2. Review the relevant architecture.
3. Use the relevant security/specialist skills.
4. Implement narrowly.
5. Add appropriate tests.
6. Produce evidence.
7. Run required reviews.
8. Validate in staging when required.
9. Resolve all blocking findings before shipping.

A high-risk change must return to the Build phase if a required gate
fails.


## 16. Skills

Skills provide repeatable procedures for specific types of work.

Agents must use the relevant skill when the task matches its purpose.

Core Software Factory skills include:

- `new-feature`
- `code-structure`
- `coding-guidelines`
- `testing`
- `evidence-driven-testing`
- `before-and-after`
- `greploop`
- `developer-learning`

Project-specific review skills may include:

- `security-review`
- `rbac-review`
- `rag-review`
- `observability-review`
- `audit-log-review`
- `migration-review`
- `data-integrity-review`

Do not create a new skill when an existing skill can be appropriately
extended.

Skills should remain focused on repeatable procedures rather than
becoming copies of the entire project specification.


## 17. Agent Behaviour — What Not To Do

Agents must not:

- Invent product requirements.
- Silently change architectural decisions.
- Bypass authorization for convenience.
- Trust frontend authorization.
- Expose restricted enterprise data.
- Give the LLM authorization responsibility.
- Add unnecessary infrastructure.
- Over-engineer the MVP.
- Add abstractions without a meaningful reason.
- Skip tests because a change appears small.
- Skip security validation for security-sensitive changes.
- Commit secrets or sensitive information.
- Hide errors.
- Modify unrelated areas of the system without justification.
- Make large unrelated refactors during feature work.
- Push directly to `main`.
- Treat Greptile as a replacement for human review or CI/CD.


## 18. Definition of Done

A change is considered complete when:

- The requirement is understood and satisfied.
- The implementation follows the approved architecture.
- Code is clean, understandable and maintainable.
- Relevant tests exist and pass.
- Security requirements have been validated when applicable.
- Appropriate evidence has been produced.
- Relevant documentation has been updated.
- Required specialist reviews have been completed.
- Greptile findings have been addressed when applicable.
- CI/CD checks pass.
- Required human review is complete.
- The change is ready for safe merge/deployment.


## 19. Instruction Hierarchy

When working on this project, use the following hierarchy:

1. Master Product Specification for product and approved system
   requirements.
2. Repository-level `AGENTS.md` as the authoritative project-level
   instruction file for engineering behaviour and project rules.
3. `CLAUDE.md` for Claude Code-specific guidance. It complements and is
   subordinate to `AGENTS.md`, and does not define project rules.
4. Relevant architecture, security and decision documentation.
5. Relevant engineering skills.
6. Task-specific instructions, provided they do not conflict with
   higher-level rules.
7. Existing implementation and tests, treated as evidence of the
   current state rather than authoritative design.

Do not change existing code or tests merely to satisfy a task
instruction if doing so would violate a higher-level rule.

When these sources appear to conflict, do not silently choose an
interpretation that could materially change product behaviour,
architecture, security or data handling.

Identify the conflict, explain the relevant options and request a
decision when necessary.

The goal is not merely to make the code work.

The goal is to build the Secure Enterprise AI Copilot as a secure,
maintainable and professionally engineered system while making the
engineering process understandable to the developers working on it.