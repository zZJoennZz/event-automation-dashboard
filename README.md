# Experience Studio — v0.3

Internal event and marketing workspace for Himaya Garden, The Edible Arts Lab and Living to Create with Odette.

The authenticated workspace uses Django REST Framework, PostgreSQL, session authentication, brand permissions and version-specific human approval. The retired local sample dashboard has been removed; only authenticated workspaces are available.

**No external publication is possible in this release.** Flodesk and Meta support read-only credential checks; Luma and other live integrations remain disconnected. Marketing generation defaults to the opt-in local ChatGPT plan, with explicit templates or separately billed API options; non-email execution creates a local simulation receipt. Flodesk is draft-only. Existing browser-only demo data is not imported into PostgreSQL.

## Quick start (native Windows installation)

Requirements: [Python 3.12](https://www.python.org/downloads/), [PostgreSQL 17](https://www.postgresql.org/download/) (with pgAdmin or psql), [Node.js 22.13+](https://nodejs.org/) and Git. Install normally on your machine; no containers are required.

### 1. Create a PostgreSQL database

Start the PostgreSQL service. In pgAdmin, connect to the local server as its administrative user. Create a login role named `studio` with a private, strong password, and a database named `experience_studio` owned by that role. The application does not need superuser rights. Alternatively, use psql:

```sql
-- Run these in the psql interactive client as the local PostgreSQL admin:
CREATE ROLE studio LOGIN;
\password studio
CREATE DATABASE experience_studio OWNER studio;
```

The `\password` command prompts privately. Create the database outside a transaction. Keep PostgreSQL listening on loopback for local development. If you already created an accessible native Experience Studio database, reuse it and skip creating another one. If your earlier development database lived inside a container volume, back it up and restore it to the native PostgreSQL server before running migrations; this revision does not move data automatically.

### 2. Configure local environment

From the project root in PowerShell (if you have a .env already, keep it and edit the existing values instead):

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(48))"
```

Set the generated value as `DJANGO_SECRET_KEY` in your local `.env`. Set `DATABASE_URL` to your database connection. Example (replace the placeholder with your URL-encoded database password):

```dotenv
DJANGO_DEBUG=true
DJANGO_SECRET_KEY=YOUR_GENERATED_SECRET
DATABASE_URL=postgresql://studio:YOUR_URL_ENCODED_PASSWORD@127.0.0.1:5432/experience_studio
BACKEND_URL=http://127.0.0.1:8000
```

Both Django and Next.js read the root `.env`; explicit environment variables take precedence. Do not commit or share real values. Provider keys are not required.

### 3. Install and migrate Django

In PowerShell from the repository root:

```powershell
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\backend\.venv\Scripts\python.exe backend/manage.py migrate
```

Migrations create the schema and three brand profiles. The Flodesk migrations preserve prior executed/rejected email history, supersede unfinished legacy-provider drafts, and separate subject/body on unfinished Flodesk drafts while revoking old approvals. If upgrading an existing database, back it up before migration.

### 4. Create Odette's account and assign access (first run)

```powershell
.\backend\.venv\Scripts\python.exe backend/manage.py create_studio_user odette
.\backend\.venv\Scripts\python.exe backend/manage.py grant_brand odette himaya owner
.\backend\.venv\Scripts\python.exe backend/manage.py grant_brand odette teal owner
# Optional, only if authorized:
.\backend\.venv\Scripts\python.exe backend/manage.py grant_brand odette living owner
```

Enter her password privately when prompted. If the account already exists, skip creation. Use the same commands for additional users, choosing `reviewer`, `member`, or `agent` as appropriate. Even a superuser has no implicit brand access.

### 5. Start both servers

Terminal 1 (root directory):

```powershell
.\backend\.venv\Scripts\python.exe backend/manage.py runserver 127.0.0.1:8000
```

Terminal 2 (root directory):

```powershell
npm ci
npm run dev
```

Open http://localhost:3000 and sign in. Next.js proxies same-origin API traffic to Django via server-only `BACKEND_URL`.

## macOS/Linux equivalent

Install Python 3.12, PostgreSQL and Node.js using the platform's normal installation process. Start PostgreSQL, create the role/database as above, then:

```bash
[ -f .env ] || cp .env.example .env
python3 -c "import secrets; print(secrets.token_hex(48))"
# Edit .env with generated secret and actual database URL.
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python backend/manage.py migrate
backend/.venv/bin/python backend/manage.py create_studio_user odette
backend/.venv/bin/python backend/manage.py grant_brand odette himaya owner
backend/.venv/bin/python backend/manage.py runserver 127.0.0.1:8000
```

In a second terminal run `npm ci` then `npm run dev`. Grant other brands only as authorized.

## Flodesk email drafts

Set the API key for the authorized Flodesk account in your existing root `.env` (only the appropriate brand variable):

```dotenv
FLODESK_HIMAYA_API_KEY=
FLODESK_TEAL_API_KEY=
FLODESK_LIVING_API_KEY=
```

Do not commit your key, use a NEXT_PUBLIC variable, or enter it in the dashboard. Restart Django after changing the environment. On the authorized brand's **Integrations** page, an owner can click **Test connection**. It performs a read-only GET of the first segment via Flodesk's documented API, using Basic authentication. No segment details or credential values are returned to the browser. Configuration alone is not proof of a working key.

Select an event and click **Generate drafts**. The backend saves a separate subject and plain-text body in PostgreSQL. Edit both, save a revision, and have an authorized human approve the current version. Approved content can be copied into Flodesk manually. The public [Flodesk API documentation](https://developers.flodesk.com/) does not document creating arbitrary broadcast campaign drafts, so drafts are stored in Experience Studio, not in Flodesk itself. No email send, subscriber write, workflow enrollment, or automatic scheduling is enabled; manual actions in Flodesk itself are outside the approval engine.

### Shared AI Settings

In the authenticated dashboard, **AI Settings** controls brand-specific model, provider, voice, audience, output language, length, additional instructions and negative prompts, with channel-specific prompts and exclusions. ChatGPT is the default for new marketing drafts across Events, Email and Social. One generation action batches selected marketing channels into a single inference request, without requiring Meta or Flodesk credentials. The owner’s authorized ChatGPT session is reused across channels for that brand; individual requests are stateless. Luma's listing always uses event facts. There is no automatic fallback to templates or paid API, and non-owners can explicitly choose templates. Existing draft reviews and approvals are unchanged.

See [ChatGPT setup](docs/chatgpt-setup.md) for the local OAuth pilot, encrypted credentials, migration, account/model selection, and limitations. Run `python backend/manage.py migrate` to apply migration 0006 before use. Generation remains draft-only.

## Meta (Facebook and Instagram)

See the [Meta setup guide](docs/meta-setup.md) for exact developer app, asset, permissions, token and environment instructions. **Integrations** contains brand-specific Facebook/Instagram identity checks; **Social** is focused on preparing and reviewing copy. No live posting, media uploads, ads or token exchange is enabled. No Meta database migration is required. Set the applicable per-brand `META_*_PAGE_ID` and `META_*_PAGE_ACCESS_TOKEN` and optionally both `META_*_INSTAGRAM_ACCOUNT_ID` and `META_*_USER_ACCESS_TOKEN`, then restart Django. A brand owner can test the connection; actual credentials must remain in the private environment.

## What to review

1. Sign in as Odette and choose an authorized brand.
2. Open Experiences or use New experience from Overview. In AI Settings connect ChatGPT or choose Templates only; generate Luma and Flodesk marketing drafts and review the resulting queue in Approval center.
3. Approve the exact Luma version and simulate execution. Open Email, generate or review a Flodesk draft, edit its subject/body and approve it. Copy approved text for manual handoff; email execution is blocked.
4. Revise a draft or edit the event and observe approval invalidation; review again. Revoke or reject a pending action.
5. Sign in using a reviewer, team member or agent account; confirm permissions and brand isolation.
6. Review server Activity as an owner/reviewer.

The v0.1 demo route, browser-only data model and sample UI have been retired. The authenticated dashboard does not yet implement guest management or guest analytics. No browser data is deleted or migrated by this frontend change. The backend tests remain the source of truth for approval and permission invariants.

## Verification

From PowerShell:

```powershell
.\backend\.venv\Scripts\python.exe backend/manage.py check
.\backend\.venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run
.\backend\.venv\Scripts\python.exe backend/manage.py test studio.tests
npm test
npm run typecheck
npm run build
```

For tests only, the PostgreSQL development role must be allowed to create a separate test database (`ALTER ROLE studio CREATEDB;` from the local DB admin; revoke with `ALTER ROLE studio NOCREATEDB;` afterward). Do not run tests against production. Stop servers with Ctrl+C; your database data persists.

See [backend API and permissions](docs/backend.md) and [integration readiness](docs/integrations.md).

## Production deployment

The Django development server and local PostgreSQL are for local development. Before deployment, use production WSGI/ASGI hosting, HTTPS ingress, private database networking, managed PostgreSQL TLS and backups, secrets manager and secure settings. Configure explicit hosts/origins and trusted proxy settings. Add MFA/SSO or an account recovery policy, edge rate limits, observability and operational review. No live publishing adapters are enabled.
