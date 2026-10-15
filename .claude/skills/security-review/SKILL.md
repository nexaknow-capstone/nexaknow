---
name: security-review
description: Review changes to the Secure Enterprise AI Copilot against the project's security criteria — authentication and access control, secrets, input validation, API and resource protection, database security, common mistakes and npm dependency checks. Use for every security-sensitive or high-risk change listed in AGENTS.md, and before any deployment.
---

# Security Review

Review the change against the seven sections below. Each section keeps
the original security notes, followed by how they apply to this project.
The project rules come from AGENTS.md and the Master Product
Specification (cited as "spec"); this skill does not add new ones.

## How to review

1. Identify what the change touches: auth, authorization, documents,
   RAG, AI, uploads, database, API endpoints, frontend, dependencies,
   secrets or infrastructure.
2. Go through every section that applies. Skip sections that clearly
   do not.
3. Report each finding with: file and line, the rule it breaks, a
   concrete failure scenario, and whether it is **blocking**.
4. Blocking findings must be resolved before the change ships
   (AGENTS.md, High-Risk Changes).
5. Confirm that security and authorization behaviour has explicit tests
   (AGENTS.md, Testing and Quality).

## 1. Authentication & Access Control

**Essential:**
- Do not build a custom authentication system from scratch unless
  there is a strong business or technical justification.
- Use trusted and well-maintained authentication providers or
  frameworks.
- Implement Role-Based Access Control (RBAC).
- Verify user permissions on the backend for every operation.
- Ensure users can only access resources they own or are authorized to
  access.
- Apply the Principle of Least Privilege.
- Regularly review and audit user roles and permissions.

**In this project:**
- Authentication uses **Clerk**; authorization stays in the backend
  (spec 13, decision 54). MFA is mandatory for Super Admin (decision
  55).
- Every protected **FastAPI** operation checks authorization in the
  backend (spec 21). The frontend is never the security boundary.
- Identity & Access owns user identity, roles, departments and user
  management rules. Documents owns document access rules and evaluates
  document visibility, using the caller's role and department from
  Identity's application layer (docs/decisions/0009). No module reads
  another module's tables or domain types to make permission decisions.
- RBAC alone does not decide data visibility: access also depends on
  department, specific user, document policy and section policy.
  **Explicit deny overrides broader access** (spec 5).
- Restricted documents are not listed or returned in search results
  (spec 5).
- **RAG permission filtering happens before retrieval.** The LLM
  receives only authorized context (spec 8, decision 73).
- **The LLM never makes authorization decisions** (spec 2.3). Check
  that no prompt, tool or model output is used to decide access.
- Security-sensitive actions are audit-logged as required (spec 16):
  logins and failed logins, role, department and permission changes,
  document lifecycle actions, unauthorized access attempts, AI query
  metadata, report generation, conversation deletion and security
  configuration changes. A Manager's out-of-scope attempt is denied,
  audited and alerts Super Admin (decision 25).
- Offboarding disables the account and revokes sessions and tokens
  immediately (spec 5).

## 2. Secrets Management

**Essential:**
- Never expose API keys in the frontend.
- Never expose OpenAI, Firebase, Supabase, Stripe, or other service
  credentials to the client.
- Store all sensitive credentials in server-side environment
  variables.
- Route requests involving secrets through the backend.
- Never commit credentials to Git repositories.
- Use a secure secrets management solution when possible.

**Red Flags** (confirm each one holds):
- No API keys are visible in browser-accessible JavaScript.
- No secrets are exposed in public files or repositories.
- Environment variables are excluded from version control.

**In this project:**
- OpenAI, Clerk secret keys and database credentials stay in the
  FastAPI backend; the React frontend calls the backend, never the
  provider directly.
- Review production frontend bundles for keys, secrets, tokens,
  internal URLs, feature flags and development artifacts (spec 13).
- Encryption keys are managed through the KMS abstraction (AWS KMS
  initially); secrets rotate automatically where supported (decisions
  102, 103).
- Secrets must not appear in logs (spec 36).

## 3. Input Validation & Secure Coding

**Essential:**
- Validate all user-provided input.
- Never rely solely on frontend validation.
- Implement validation on the backend.
- Sanitize user input before processing.
- Protect against SQL Injection.
- Protect against Command Injection.
- Protect against Cross-Site Scripting (XSS).
- Restrict input size, format, and data type.
- Validate uploaded files before processing.

**Forms:**
- Enforce minimum and maximum input lengths.
- Validate expected formats (email, phone number, date, etc.).
- Ensure error messages do not expose sensitive information.

**In this project:**
- Validation happens in the FastAPI backend at the inbound adapter,
  before any use case runs (spec 13).
- Uploads follow the file security pipeline: validation → size/type
  checks → malware scan → content validation → approval → processing.
  Only approved content enters extraction and RAG (spec 15). Suspicious
  files are blocked, audited and reported.
- Prompt-injection protection is mandatory: keep instructions separate
  from retrieved content, and validate and sanitize document inputs.
  Retrieved content is never treated as trusted instructions (spec 13,
  decision 82).
- Errors use the standardized API error format; technical details go to
  logs and observability, not to users (spec 21).

## 4. API & Resource Protection

**Essential:**
- Implement rate limiting on critical endpoints.
- Limit requests per user.
- Limit requests per IP address where appropriate.
- Define usage limits for resource-intensive operations.

**Especially Important for AI Applications:**
- Limit access to AI model endpoints.
- Define user quotas and usage restrictions.
- Monitor token consumption and API usage.
- Detect unusual or abusive usage patterns.
- Configure spending limits and billing alerts.

**In this project:**
- Rate limiting applies across authentication, API, AI, uploads,
  processing, reports, exports, admin operations and background jobs,
  by user, IP, global, department and operation as appropriate (spec
  18, decision 81).
- AI usage always has limits: per user, global, and for expensive
  operations. Operations stop when a limit is reached and the UI says
  why (spec 18).
- Token and cost usage is visible to administrators and observability
  (Langfuse) (spec 17, 18).
- Paid AI usage must never be uncontrolled (spec 18).
- Background jobs have resource limits so one job cannot exhaust the
  system, and never share data, context or permissions (spec 20).

## 5. Database Security

**Essential:**
- Ensure the database is not publicly accessible without
  authorization.
- Implement database access rules and permissions.
- Users can only view authorized records.
- Users can only modify authorized records.
- Verify permissions before every CRUD operation.
- Use parameterized queries.
- Avoid manual SQL string concatenation.

**Data Isolation:**
- Prevent users from accessing other users' data.
- Verify ownership before returning records.
- Apply tenant isolation in multi-tenant applications.
- Differentiate permissions between standard users and administrators.

**In this project:**
- **PostgreSQL** is private, behind least-privilege network controls,
  and never publicly reachable (spec 25, decision 104).
- Permission checks run in the use case before every create, read,
  update or delete, including pgvector retrieval queries.
- Use parameterized queries everywhere, including hybrid search
  (spec 13).
- The MVP is single-company: no multi-tenancy model is added (decisions
  83, 84). Isolation still applies between users, departments and
  policies.
- Super Admin, Manager and Employee have different capabilities;
  Managers act only within their permitted scope (spec roles table).
- Historical chat content tied to a source the user can no longer
  access is hidden (spec 9).

## 6. Common Security Mistakes to Avoid

**Critical:**
- Exposing API keys in frontend code.
- Relying solely on frontend validation.
- Building a custom authentication system without sufficient expertise
  or a justified business need.
- Failing to implement rate limiting on public APIs.
- Allowing unrestricted access to database records.
- Storing credentials or secrets in source code repositories.
- Failing to enforce authorization checks on backend endpoints.
- Trusting client-provided data without server-side verification.
- Building SQL queries through string concatenation.
- Displaying error messages that reveal sensitive system information.
- Granting excessive permissions to users or services.
- Failing to log and monitor critical application activities.
- Leaving critical endpoints unprotected against abuse or automation.
- Allowing users to access data belonging to other users.
- Exposing sensitive information through logs, API responses, or
  debugging tools.
- Deploying an application without performing a basic security review.

**Also check in this project:**
- Retrieval that runs before permission filtering, or passes
  unauthorized chunks to the LLM.
- Any authorization decision delegated to the LLM.
- Unused, debug or test endpoints and mock configuration left in
  production (spec 13).
- Numeric relevance scores or restricted document details exposed to
  users (spec 8, decision 23).

## 7. NPM Dependency Check

- Run `npm audit`.
- Commit the package lockfile to the repository.
- Perform an audit every month.

**In this project:** this applies to the React/TypeScript frontend. The
monthly security audit is a project requirement (spec 13). The notes do
not cover Python backend dependencies; raise it with the developer
rather than assuming a tool or schedule.
