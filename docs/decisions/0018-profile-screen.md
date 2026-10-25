# 0018. Profile screen

- **Status:** Accepted
- **Date:** 2026-10-22

## Context

Job titles (0015) could only be set through Swagger at `/docs`, which
needs a Clerk session token pasted by hand. Clerk session tokens live
about 60 seconds (5 seconds of clock skew allowed), so a token copied from
the browser has usually expired by the time the request runs, and the
backend correctly answers 401. The demo needs a way to set a title from
the application itself, without weakening authentication or the rule that
only a Super Admin changes titles.

## Decision

- **A Profile screen**, in the navigation for every signed-in user. It
  shows name and email (from Clerk), and job title, department and
  security role (from `GET /identity/me`) as separate fields.
- **Role and department are read-only.** They are security settings
  managed through provisioning (0007); the screen offers no way to change
  them.
- **Only a Super Admin can edit their own job title here**, through the
  existing `PUT /identity/users/{id}/job-title`. Others see their title
  read-only. The backend still decides (403 and an audited denial).
- **The user id comes only from `GET /identity/me`**, which the backend
  derives from the verified token. It is checked to look like a Clerk user
  id and URL-encoded before it goes into the path, and the answer must be
  about the same user. No typed text becomes an id.
- **Validation mirrors the backend** (trimmed, at most 100 characters, no
  control characters); an empty field removes the title (`null`). The
  backend's three fixed validation messages are translated (`apiPutJson`
  keeps the `detail`, as uploads do in 0016); anything else gets generic
  text.
- **After saving, the signed-in user is read again** (`refreshUser` on the
  auth context) so the header shows the stored title.

## Consequences

- No backend change: the endpoint, its authorization and its audit event
  (`user.job_title_change`) stay as in 0015.
- Swagger remains usable for other calls, but only with a fresh token.
- Pending: Super Admins setting other users' titles from the screen,
  which needs the user list on the Admin screen.

## Alternatives considered

- **Let every user set their own title:** a change to 0015's
  authorization, and a title is shown to others as fact.
- **Longer-lived tokens or a cookie-based Swagger login:** changes the
  Clerk setup and weakens authentication for convenience.
- **Typing the user id into the form:** invites changing someone else's
  title by mistake.
