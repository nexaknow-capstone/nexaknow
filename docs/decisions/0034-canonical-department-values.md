# 0034. Canonical department values

- **Status:** Accepted (approach, Python/PostgreSQL parity and one
  validation policy approved by Martin, 2026-11-30)
- **Date:** 2026-11-30
- **Supersedes:** in part 0016 (department ids were lowercase and trimmed
  only where the frontend sent them; the backend now enforces it)

## Context

Departments decide access: a document rule can allow or deny a department
(0009), a Manager acts only within their own department, and the Copilot
retrieves only what the Documents rules allow (0022, 0027). 0016 made
department ids lowercase and trimmed, but only in the frontend, and
recorded that "the backend does not normalize departments yet".

The backend compared departments exactly, in the domain
(`AccessRule.applies_to`, Manager checks) and in the SQL listing filter.
Identity lowercased a department when it was changed, but not when a user
was provisioned. So a rule `deny department "Finance"` sent to the API
never matched the department `finance`: the deny was silently ignored and
a broader allow granted access (fail open). A user provisioned as
`Finance` slipped past every `finance` deny in the same way.

A first fix used Python's `strip()`/`lower()` in the domain and
PostgreSQL's `trim()`/`lower()` in SQL. Those are not the same functions:
they differ on Unicode whitespace and letters, and PostgreSQL's depend on
the locale, so the SQL filter and the domain could disagree about one
stored value.

## Decision

- **One canonical form.** A department is compared as its canonical form:
  the ASCII whitespace characters space, tab, line feed, carriage return,
  vertical tab and form feed removed from both ends, then the letters
  `A`–`Z` lowercased. Nothing else changes. `Finance`, ` finance ` and
  `\tFINANCE\n` are all `finance`; `Recursos Ñandú` keeps its `Ñ`.
- **Python/PostgreSQL parity.** Python applies it with
  `str.strip(<those six>)` and `str.translate`
  (`canonical_department`). The SQL listing filter applies the same steps
  with `translate(btrim(value, <those six>), 'A…Z', 'a…z')`. Both are
  character-for-character operations with no locale, so they give the same
  result for any text; a test runs the SQL expression on PostgreSQL and
  compares it with Python.
- **Compared canonical everywhere:** document rules, the caller
  (`Principal`), the owning department, the Manager upload, deletion and
  rule-scope checks, and the SQL filter. Values already stored are put in
  the canonical form when read and compared, so no migration is needed.
- **One validation policy where values are written.** A department being
  written is accepted only if its canonical form is 1–255 characters, has
  no control characters (U+0000–U+001F, U+007F) and no other whitespace at
  either end (such as a non-breaking space). Otherwise it is refused with
  422. The same rule applies in both APIs:
  - Identity: provisioning (`POST /identity/users`, and the bootstrap
    command) and access changes (`PUT /identity/users/{id}/access`).
  - Documents: the owning department on upload and department rules on
    upload and approval. Department values are passed to the rule as sent,
    as in Identity; role and user rule values are trimmed as before.
  The order of checks is unchanged: upload, provisioning and access
  changes refuse and audit a caller who may not act (403) before the
  department is validated; approval checks its replacement rules before
  the review, as it did before.
- **Stored values are never rejected on read.** Rules and documents are
  rebuilt from stored rows, so the domain objects only put departments in
  the canonical form; validation happens where values are written. A
  stored value that would fail validation, such as one with a control
  character, is read normally and matches no department, as before.
- **Unchanged:** roles, permissions and ownership. Role and user rules are
  never rewritten (Clerk user ids are case-sensitive). An applicable deny
  still wins over any allow.

## Consequences

- A capitalised department deny, new or already stored, now applies;
  capitalised allows and a Manager writing their own department in capitals
  now work. The Copilot benefits without any change to retrieval, since it
  uses the Documents rules.
- Only ASCII letters change case. Department ids in use are ASCII (`it`,
  `hr`, `finance`, `operations`); a department with a non-ASCII capital
  letter is case-sensitive in that letter.
- Inputs the documents API used to accept after trimming any Unicode
  whitespace (for example a leading non-breaking space) are now refused,
  as Identity already refused them.
- Production data was not inspected. Read-only checks for values not yet
  canonical, which work correctly but can be tidied by a Super Admin:
  `SELECT count(*) FROM document_access_rules WHERE subject_type =
  'department' AND subject_value <> lower(btrim(subject_value));` and the
  same pattern on `documents.owning_department` and `users.department`.
  A stored value containing a control character matches no department;
  `subject_value ~ '[[:cntrl:]]'` finds one.
- The canonical form and validation are written twice, in Documents and
  in Identity, because Documents must not depend on Identity's domain
  (0009); a test checks that both give the same result for the same input.

## Alternatives considered

- **PostgreSQL `lower(trim(…))` in SQL:** simpler, but not the same
  function as Python's; the two could disagree about a stored value.
- **Validating in the domain constructors:** one row stored before
  validation existed would then raise on every read, breaking the
  Documents list and the Copilot for everyone who can see that document.
- **A data migration to rewrite stored values:** not needed, since values
  are compared in canonical form; local data was already canonical, and
  production was not inspected.
- **Trimming all Unicode whitespace in both APIs:** would accept more
  input, but SQL could not repeat that trim exactly, and Identity would
  have to start validating some departments before authorization.
- **Merging the open pull request #61:** it normalized only rules and
  only with Python's functions, leaving users, the owning department and
  the SQL filter inconsistent.
