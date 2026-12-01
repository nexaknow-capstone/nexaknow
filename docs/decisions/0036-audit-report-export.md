# 0036. Audit report export

- **Status:** Accepted (backend-generated CSV and XLSX, POST, a 10,000-event
  cap, no identifiers, an "About this report" sheet, 10 exports per hour and
  auditing of failed exports approved by Martin, 2026-11-30)
- **Date:** 2026-11-30

## Context

After applying the audit log filters (0035), a Super Admin needs the
matching events as a file. `GET /audit/events` returns at most the newest
200 events and has no paging, so a report cannot be built from what the
screen shows. The specification requires that report generation is audited
(sections 11 and 16), that generated files are temporary outputs and not
stored as documents (section 11), and that exports are rate-limited
(section 13). `openpyxl` is already a backend dependency; the frontend has
nothing that writes `.xlsx`.

## Decision

- **`POST /audit/events/export`**, generated on the backend. A JSON body
  carries `format` (`csv` or `xlsx`) and the same optional filters as
  `GET /audit/events` (action, outcome, actor, department, `from`, `to`),
  with the same validation; unknown fields are refused. POST rather than
  GET: an export is an action that is audited and counted against a limit,
  which a browser or proxy must not repeat or prefetch, and a filter such as
  a person's id stays out of URLs and their logs.
- **Every matching event up to 10,000**, newest first, read in one query of
  cap + 1 rows. More than 10,000 matches are refused with 422 ("Narrow them
  to export a report"); a report is never truncated. No matches give a
  header-only report.
- **Order:** Super Admin only (403, audited); 10 exports per hour per user
  (429 with `Retry-After`, per process like the Copilot limit, FD-12); then
  the period (422); then the cap.
- **Audit (`audit.export`, no target):** `success` before the file is
  returned, committed first, so no file leaves without its record; `denied`
  for a refused caller; `failed` when more than 10,000 events match. Limited
  (429) and invalid (422) requests are not recorded, as for invalid audit
  log filters (0019).
- **Content: readable values only.** Columns Recorded (UTC), Actor,
  Department, Action, Outcome, Target. No Clerk id, document or event UUID,
  or stored action name. Names come from Identity's `list_users` and
  Documents' Super Admin listing and deleted-document listing, each read
  once per report through an Audit `ReportNames` port (as in 0009 and 0035);
  targets that cannot be named get the screen's plain descriptions.
- **Formats, built in memory and never stored:** CSV as UTF-8 with a
  byte-order mark; XLSX with `openpyxl`, a sheet "Audit events" (bold
  header, frozen first row, UTC dates as date cells) and a sheet "About this
  report" (time generated in UTC, the generating user's name, the record
  count and the applied filters in readable form).
- **Formula injection:** in both formats, a value starting with `=`, `+`,
  `-`, `@`, a tab or a carriage return is prefixed with `'`. Characters
  Excel refuses in a cell are dropped from XLSX cells.
- **Response:** `Content-Disposition: attachment;
  filename="nexaknow-audit-report-YYYYMMDD-HHMM.csv|xlsx"` (UTC),
  `X-Report-Events` with the row count, and `Cache-Control: no-store`.
- **Screen:** a Generate Report button with a choice of CSV or Excel,
  disabled when the current filters show no events, sends the screen's
  active filters and downloads the file, with loading, error and success
  states.

## Consequences

- The labels for actions, departments, actors and targets exist twice: in
  the frontend (Audit screen) and in `audit/adapters/outbound/report/
  labels.py`. A change to one must be made to the other; tests on each side
  pin their own copy.
- A report names people and documents as they are now (current names, the
  current file name), like the screen; the evidence is the stored event.
- A report of 10,000 events is built in memory in one request; the cap
  bounds its size.
- With several backend instances each counts its own exports (FD-12).
- Exports are the first audited reads of the audit trail; ordinary reads of
  the audit log stay unaudited (0019).

## Alternatives considered

- **Building the files in the browser:** one copy of the labels, but `.xlsx`
  would need a new library or a hand-written ZIP writer, and the cap,
  auditing and limit would still need a backend endpoint.
- **GET with query parameters:** simpler to link to, but a repeated or
  prefetched request would add audit records and use up the limit, and
  filters would appear in logs.
- **Truncating at the cap:** a report that silently misses events is
  misleading evidence.
- **Including event ids for traceability:** UUIDs are not shown to people;
  the time, actor and action identify an event in the stored trail.
