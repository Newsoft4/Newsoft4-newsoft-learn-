# Changelog

## 1.2.0 · 19 December 2026

- The published service answers at `https://www.learn.newsoftplc.net` only. Other host names are refused and the bare name redirects.
- API responses carry `Cross-Origin-Resource-Policy: same-origin`. The API description is served at `/api/openapi.json`.
- Private-server hosting: `.env` settings file, `deploy/setup.sh`, `passenger_wsgi.py` for cPanel, systemd and nginx examples, `DEPLOY.md`.

## 1.1.0 · 18 December 2026

### Added
- Demonstration mode with a private, fictional sample class per visitor (`bash start.sh demo`).
- Lecturers: edit a published reading (`POST /api/revise/`), structure check, needs-reply filter, copy join code, reading totals.
- Students: saved drafts, dark theme, reading status in the library, text-only questions and replies (`/text/messages/`), download of own records (`GET /api/export/`).
- Security: forced change of issued passwords, hourly limits (HTTP 429), audit record, retention command, JSON response for failed CSRF checks on the API.
- Privacy notice at `/privacy/`, app manifest and icons, branded 403, 404 and 500 pages.
- Server audio is cached after first conversion.

### Changed
- `/` shows the sign-in page to signed-out visitors instead of redirecting.
- Display preferences now apply on the sign-in and text-only pages.

### Database
- Migration `0003_security_and_revision` adds `Person.must_change`, `Material.revised` and `AuditEvent`.

## 1.0.0 · 18 December 2026
- Pilot release.
