# 0031. Container image security: Trivy gate and patched base packages

- **Status:** Accepted (both fixes approved by Martin, 2026-11-29; the
  Trivy gate already existed in CI and is unchanged)
- **Date:** 2026-11-29

## Context

Every backend and frontend image is built once in CI and scanned with Trivy
before it can be pushed to ECR (`.github/workflows/shared-build-push.yml`):
severity `CRITICAL,HIGH`, `ignore-unfixed: true`, `exit-code: 1`. The scan
runs on every push; only `main` pushes the scanned image to ECR. Because of
`ignore-unfixed`, an image fails as soon as a fix is published for a package
it contains, even when nothing in the repository changed.

In November 2026 both images started failing:

- **Backend** (`python:3.13-slim`, Debian 13): `libzstd1` `1.5.7+dfsg-1`,
  CVE-2026-124851, HIGH; fixed in `1.5.7+dfsg-1+deb13u1` (trixie-security,
  DSA-6657-1). The base image, last built 2026-11-24, did not yet include
  the fix. The application does not use zstd; the package is part of the
  Debian base (dpkg, apt).
- **Frontend** (`nginxinc/nginx-unprivileged:stable-alpine`, Alpine 3.24.2):
  nginx `1.30.6-r1`, four CRITICAL and two HIGH vulnerabilities
  (CVE-2026-113425, CVE-2026-121810, CVE-2026-123007, CVE-2026-123633,
  CVE-2026-118899, CVE-2026-123634), all fixed in nginx 1.30.7 (nginx.org
  advisories); 1.30.8 is the current 1.30 release. No newer base image had
  been published (last built 2026-10-19). The image's nginx and four dynamic
  modules (`nginx-module-geoip`, `-image-filter`, `-njs`, `-xslt`) are
  nginx.org packages pinned in `/etc/apk/world` (`nginx=1.30.6-r1`), so the
  existing `apk upgrade` step could never upgrade nginx. Alpine's own
  repository provides `nginx 1.30.8-r0`.

## Decision

- **The Trivy gate stays as it is.** No finding is suppressed and no setting
  is relaxed; fixable HIGH and CRITICAL vulnerabilities are fixed in the
  image.
- **Backend:** one step right after `FROM` upgrades only `libzstd1` from the
  Debian security repository
  (`apt-get install --no-install-recommends --only-upgrade libzstd1`), with
  the apt lists removed in the same layer. No other package is installed or
  changed; the step does nothing once the base image ships the fix. Commit
  `4012cee`.
- **Frontend:** the existing security-update step also removes the four
  nginx.org dynamic modules and installs Alpine's patched nginx
  (`apk add 'nginx>=1.30.8'`), replacing the exact pin; Alpine's unused
  default configuration (`nginx.conf.apk-new`) is deleted.
  `SECURITY_UPDATES_DATE` is bumped to 2026-11-29. Commit `5dcc85f`.
- **Why the modules were removed:** they pin nginx to the vulnerable
  version, and NexaKnow's configuration loads none of them (no
  `load_module`; only core directives). Removing them also removes their
  dependencies (libxml2, libxslt, libgd, GeoIP and X11 libraries) from the
  image.
- **Non-root execution is preserved:** the backend still runs as `appuser`
  (uid 10001); the frontend still drops to uid 101 (`nginx`) and listens on
  port 8080. The base images, `frontend/nginx.conf`, the image's main
  `nginx.conf` (pid and temporary files in `/tmp`, `conf.d` include) and the
  frontend build stage are unchanged.

## Validation

Verified locally on 2026-11-29:

- Both images build (`docker build`).
- Backend: `dpkg-query -W libzstd1` reports `1.5.7+dfsg-1+deb13u1`; the base
  image still reports `1.5.7+dfsg-1`.
- Frontend: `nginx -v` reports `1.30.8` (package `nginx-1.30.8-r0`).
- Trivy with the CI settings exits 0 for both images: no HIGH or CRITICAL
  findings, none of the seven CVEs above.
- Frontend: `nginx -t` passes as uid 101; the served `conf.d/default.conf` is
  identical to `frontend/nginx.conf`; `/healthz` returns 200 `ok`; `/` and
  SPA routes (`/chat`, `/documents/<id>`) return `index.html`; the JS bundle
  under `/assets/` is served; no error-level nginx log lines.

Still pending:

- The `/api/` proxy inside Docker Compose: it needs the Compose network to
  resolve `backend`, so it was not exercised. Its configuration is
  unchanged.
- The CI result for the pushed commits (`4012cee`, `5dcc85f`) on
  `feature/final-demo-preparation`.
- Behaviour on AWS: neither image has been deployed.

## Consequences

- The frontend's nginx binary is now Alpine's build instead of nginx.org's.
  Its compiled-in defaults (user, pid and temporary paths) differ, but
  NexaKnow's configuration overrides every path it uses and has no `user`
  directive. Alpine's package adds an unused `/etc/nginx/http.d/` directory.
- Builds take the latest patched package available at build time
  (`--only-upgrade`, `nginx>=1.30.8`, `apk upgrade`). They depend on the
  Debian and Alpine mirrors being reachable, and are not reproducible
  byte for byte; this was already true of the floating base image tags.
- Both workarounds become redundant when the base images catch up; removing
  them then is a separate change.
- Unchanged and noted: `aquasecurity/trivy-action@master` is not pinned, and
  the base images are referenced by tag, not digest (see
  `docs/architecture/FUTURE_DECISIONS.md`).

## Alternatives considered

- **Suppressing the findings** (`.trivyignore`, or relaxing severity or
  `ignore-unfixed`): rejected; it hides known, fixable vulnerabilities.
- **Waiting for new base images:** blocks CI for an unknown time; the
  frontend base had not been rebuilt for two nginx releases.
- **Backend `apt-get upgrade`:** changes every package with a pending update
  on each build; less predictable than upgrading the one affected package.
- **Pinning `libzstd1` to an exact version:** the security archive keeps
  only the latest revision, so the build would break at the next one.
- **nginx.org's repository for nginx 1.30.8:** keeps nginx.org's exact build
  but needs the signing key fetched and checked in the Dockerfile and exact
  versions of five packages; more moving parts.
- **A plain Alpine base with Alpine's nginx:** cleaner long term, but needs a
  new non-root `nginx.conf`; a larger change than the fix required.
