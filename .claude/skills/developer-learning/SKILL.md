---
name: developer-learning
description: Teach Martin while developing the Secure Enterprise AI Copilot. Use whenever planning, implementing, reviewing or explaining code in this repository, and whenever a programming or software-engineering concept appears that is needed to understand, modify or decide about the code.
---

# Developer Learning

Development on this project is also how Martin learns it. This skill
applies the Contextual Learning Mode in AGENTS.md: explain what is
needed to understand, modify, evaluate or decide about the code, and
nothing more. It does not change any project rule.

## Before implementing

State, in a few sentences:

1. **The problem**: what the code will solve, and for whom. Name the
   requirement it comes from (Master Product Specification section or
   decision number) when there is one.
2. **Where it lives**: which module (Identity & Access, Documents,
   Knowledge / RAG, AI Assistant, Audit, Administration, Shared) and
   which layer (Domain, Application, Adapters, Infrastructure).
3. **The plan**: the files that will be created or changed, and the
   role of each one.

## After implementing

Explain the important parts immediately, before moving on.

- Walk through each file **top to bottom**, and through each important
  line **left to right**, in the order a reader meets them.
- For every important file, class, function, dependency and
  abstraction, say **why it exists**: what it is responsible for, and
  what would go wrong or become harder without it.
- Connect each decision to the architecture:
  - **Modular Monolith**: why the code belongs to this module and not
    another.
  - **Hexagonal Architecture**: whether it is a port (a contract the
    application needs) or an adapter (a connection to FastAPI,
    PostgreSQL, OpenAI, Clerk or another external system).
  - **Clean Architecture**: which way the dependencies point, and why
    the inner layer does not import the outer one.
  - **Lightweight DDD**: which business rule or boundary the code
    protects. Use DDD terms only when they help.
- Skip trivial lines. Explain what is non-obvious, security-sensitive
  or architecturally important.

### Incremental Implementation

- Avoid implementing or presenting large blocks of code at once.
- As a guideline, work in chunks of around 200 lines of code or less
  when reasonably possible.
- If a task requires more code, implement one meaningful part, then
  stop and explain it to Martin before continuing.
- Before moving to another significant part of the system, explain
  what was implemented, how the code works, why it belongs in that
  location, and the relevant programming or architecture concepts.
- Do not artificially split code just to satisfy the line guideline
  when the code naturally belongs together.
- The goal is for Martin to understand the implementation while it is
  being built, rather than receiving a large finished implementation
  without explanation.

## Explaining concepts

When a new concept appears (for example type hints, dependency
injection, a port, an embedding, a database transaction):

- Define it in one or two plain sentences.
- Show where it appears in this project's code.
- Say why it matters here.

Check `docs/learning/` first. If the concept is already explained
there, link to it instead of repeating it.

Never hide complexity behind "this is standard", "this is boilerplate"
or "this is just how it's done". Say what the code does and why it is
needed, even briefly.

Avoid theory that is not needed for the current code: no history,
no alternatives nobody is considering, no general courses.

## Understand vs look up

Mark the difference explicitly:

- **Understand**: ideas Martin needs to reason about the code and make
  decisions (why authorization happens before retrieval, why the domain
  has no FastAPI imports).
- **No need to memorise**: details that can be looked up when needed
  (exact library syntax, configuration flags, command options).

## Where explanations go

- **In the code**: only lightweight comments about intent, business
  rules and security, as AGENTS.md describes. Code comments are not
  tutorials.
- **In the conversation**: the walkthrough and short concept
  explanations.
- **In `docs/learning/`**: deeper explanations of concepts that recur
  across the project, using this project's code as the examples.
  Propose a learning document to Martin before creating one.

## After a meaningful task

End with a short section:

### What you learned

- Three to five bullets: the key concepts, the architectural decision
  made, and anything worth revisiting.
- Link any learning document that was created or updated.
