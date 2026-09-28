# CLAUDE.md

Claude Code-specific instructions for this repository.

@AGENTS.md

## Read AGENTS.md first

AGENTS.md is the project-wide engineering instruction set and is
imported above. Read it before working on the repository.

AGENTS.md is the authoritative project-level instruction file. This
file does not define project rules; it only describes how Claude Code
should work within AGENTS.md.

## Product Documents

The Master Product Specification at
`docs/product/master-product-specification.md` is the authoritative
source for current product and engineering decisions. The Final Project
Report at `docs/product/capstone-final-report.md` is historical and
contextual evidence. AGENTS.md defines this relationship.

- Read the specification from the file instead of asking the developer
  for it. Search it for the relevant section or decision number rather
  than loading it all for every task.
- The specification's tables (roles, document stages, sensitive-data
  policy, technology stack, decision register, glossary) are grouped
  near the end of the file, not inside their sections. Check them
  before concluding that something is not specified.
- Ask the developer when current product or engineering requirements
  cannot be resolved from the Master Product Specification and the
  applicable repository rules. Do not use the Final Project Report,
  existing code, tests or general knowledge to invent or fill a missing
  current requirement.

## Claude Code Usage

- **Skills:** if a skill named in AGENTS.md is not available in the
  current session, say so and follow AGENTS.md directly. Do not create
  or change skills unless the developer asks.
- **Decisions:** when AGENTS.md requires developer confirmation, ask
  before editing files. Use plan mode or a direct question for
  decisions with several options.
- **Subagents:** a subagent does not inherit this conversation. Tell it
  to read AGENTS.md and this file, and give it a narrowly scoped task.
- **Memory:** Claude's auto memory and earlier conversations are not
  project documentation. Record decisions in the repository as
  AGENTS.md describes.
