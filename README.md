# Experience Studio — v0.2

Internal event and marketing workspace for Himaya Garden, The Edible Arts Lab and Living to Create with Odette.

v0.2 adds a Django REST Framework backend, PostgreSQL, session authentication, brand membership permissions and a transactional, version-specific human approval engine. The default route is now the authenticated workspace. The original v0.1 dashboard (all local sample functionality) remains at **/demo**.

**No external publication is possible in this release.** OpenAI, Luma, Meta and other API integrations are not connected; server draft generation uses templates, and execution creates a strictly local simulation receipt. No migration of v0.1 browser demo data is performed.

## Quick start (Windows/macOS/Linux)

Requirements: Docker Desktop with Compose, Node.js 22.13+ and npm. Clone or switch to this branch, then from the repository root:

```bash
# Windows PowerShell: Copy-Item .env.example .env
# macOS/Linux: cp .env.example .env
node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
node -e "console.log(require('crypto').randomBytes(48).toString('hex'))"
```

Put the first generated value in `POSTGRES_PASSWORD` and the second in `DJANGO_SECRET_KEY` in **your local .env file**. Use hex for the database password so it is URL-safe. Do not share or commit these values.

```bash
docker compose up -d --build
docker compose logs backend
```

The backend applies migrations, creates the three brand profiles, and listens on 127.0.0.1:8000. PostgreSQL stays on the private Compose network. Wait until the backend reports ready.

Create a **normal team account**, entering its password privately at the prompt, and grant the brands it should access:

```bash
docker compose exec backend python manage.py create_studio_user odette
docker compose exec backend python manage.py grant_brand odette himaya owner
docker compose exec backend python manage.py grant_brand odette teal owner
# Optional, only if authorized:
docker compose exec backend python manage.py grant_brand odette living owner
```

For additional accounts, use the same create command and grant `reviewer`, `member`, or `agent` as appropriate. No accounts or passwords are seeded. No user, including a Django superuser, has implicit API access to all brands.

```bash
npm ci
npm run dev
```

Open http://localhost:3000 and sign in. Visit http://localhost:3000/demo for the independent original prototype. The Next.js server proxies same-origin API traffic to Django (server-only `BACKEND_URL`).

## Development without Docker

Run a PostgreSQL 17 server locally and create a database/user with appropriate permissions. Set the environment variables in the shell that launches Django: `DJANGO_DEBUG=true`, generated `DJANGO_SECRET_KEY`, explicit `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` as shown in .env.example, and a valid `DATABASE_URL=postgresql://USER:URL_ENCODED_PASSWORD@127.0.0.1:5432/DB`. Django does not automatically load a .env file. In `backend/` create and activate a Python 3.12 venv, install `requirements.txt`, run `python manage.py migrate`, create a user and grant membership as above (without the Docker prefix), and run `python manage.py runserver 127.0.0.1:8000`. Then start Next.js at the root.

## What to review

1. Sign in as Odette and select an authorized brand.
2. Create an event, generate Luma and marketing drafts, and open Approval Center.
3. Approve the exact Luma version and simulate execution. Then approve a marketing draft and simulate execution. A future schedule cannot execute early.
4. Revise a draft or edit the event and observe approval invalidation; review again. Revoke or reject a pending action.
5. Sign in as a reviewer (marketing only), team member (drafts only), or agent (generation/revision only). Verify permissions and brand isolation. Role assignment is not editable in the browser.
6. Review the server-side Activity feed as an owner/reviewer.

`/demo` has the richer v0.1 UI (sample guests, marketing, agents, analytics, integration checklist) but is strictly local. Real guest management, agent configuration and analytics have not been migrated to the authenticated workspace yet. Never enter real secrets or guest personal data in the demo.

## Verification

```bash
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py test studio.tests
npm test
npm run typecheck
npm run build
```

Django's test runner creates a separate temporary PostgreSQL test database; the configured development DB role must be allowed to create databases. Do not run tests against production. Use `docker compose down` to stop the development stack; do not add `-v` unless you intend to delete the local database.

See [backend API and permission contract](docs/backend.md) for endpoints, security and deployment limitations. See [integration readiness](docs/integrations.md) for future API setup.

## Production deployment

The Compose stack and Django development server are for local development, not production. Before deployment, use a production WSGI/ASGI server, HTTPS ingress, managed PostgreSQL with TLS and backups, private Django networking, secrets manager, hardened settings and audit/log retention. Configure explicit hosts/origins and secure HTTPS proxy settings only with a trusted reverse proxy. Have the security configuration reviewed; add SSO/MFA or a password-reset policy, edge rate limits, monitoring, backup recovery and operational user management. No live publishing adapters are enabled.
