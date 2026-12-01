# 0016. Document upload UI

- **Status:** Accepted. Superseded in part by 0034: the backend now stores
  and compares every department in one canonical form and refuses values
  that would not compare the same way in Python and PostgreSQL
- **Date:** 2026-10-22

## Context

`POST /documents` existed (0013), but the frontend had no way to upload:
the simulated form was removed with the mock document model (0014). The
upload screen needs explicit access rules (0009, 0013), and it has to tell
the uploader why an upload failed. Two failures share status 422 (an
invalid file and a file blocked by the malware scanner), so the status
alone cannot tell them apart, while 0014 said error bodies are never read.
Departments are compared exactly (0009), but nothing fixed how they are
written.

## Decision

- **An upload form on the Documents screen**, shown to Super Admins and
  Managers; the backend still decides every upload. It accepts only PDF,
  TXT, CSV, DOCX, XLSX and PPTX up to 25 MiB and checks this before sending,
  to avoid pointless uploads; the backend's own checks stay authoritative.
- **Explicit access rules only.** The uploader adds allow or deny rules one
  by one; none are added by default, and an empty list is sent as `[]`.
  Super Admins can write `role` and `department` rules; Managers only rules
  for their own department, which is all the backend allows them (0009).
  `user` rules are not offered yet: the frontend has no user directory.
- **Department ids are lowercase and trimmed** (`it`, `finance`) wherever
  the frontend sends them: the owning department and department rules.
  A Manager's department is fixed to their own.
- **Upload errors read the backend's `detail` text** (this supersedes 0014's
  "error bodies are never read" for uploads only). `apiPostForm` keeps a
  short string `detail` on the `ApiError`, never logged; the form shows a
  message only for the backend's known texts, such as "File was blocked by
  malware scanning", and generic text for anything else. `apiGet` still
  never reads error bodies.
- **After a successful upload** the form shows the stored status and the
  Documents list reloads from the backend; the Dashboard reloads whenever
  it opens. Messages never claim that nothing was stored unless the backend
  guarantees it (blocked or unscanned files, uploads unavailable).

## Consequences

- Departments written with capitals before this decision do not match
  lowercase rules; existing data has only `it`.
- The backend does not normalize departments yet; other API clients must
  send lowercase ids.
- Pending: `user` rules in the UI, a department list instead of free text
  for Super Admins, and approving or rejecting uploads (a separate
  decision).

## Alternatives considered

- **Map errors by status only:** an infected file and an unsupported type
  would show the same message.
- **Show the backend's `detail` as is:** any future or internal message
  would reach users unchecked.
- **A default rule for the owning department:** grants access nobody chose
  (rejected in 0013).
