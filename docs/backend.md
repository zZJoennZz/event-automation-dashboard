# Backend contract — v0.3

Django 5.2 / Django REST Framework / PostgreSQL. Next.js uses a server-only same-origin proxy in `app/api/[...path]/route.ts`. There is no browser-readable token in localStorage and no cross-origin API requirement. The frontend receives a Django masked CSRF token from a same-origin endpoint and keeps it in memory. The session cookie is HttpOnly, SameSite=Lax; both cookies and redirect/HSTS are hardened outside debug mode. Login and logout are explicitly CSRF-protected, including anonymous login. Passwords use Argon2 with Django validators. A PostgreSQL counter rate-limits login attempts per account and source connection, returning 429 with a generic message. Since proxy traffic shares a backend source IP, apply appropriate per-client limits at the trusted ingress; periodically run `manage.py prune_login_attempts` and `manage.py clearsessions`. No MFA, SSO, public signup or password reset workflow yet. The deployment administrator provisions accounts and grants/revokes memberships using CLI commands, never in the untrusted browser.

## Permissions (per brand)

| Action | Owner | Marketing reviewer | Team member | Agent |
| --- | --- | --- | --- | --- |
| Read brand's events/drafts | Yes | Yes | Yes | Yes |
| Create/edit events | Yes | Yes | Yes | No |
| Archive never-published events | Yes | No | No | No |
| Generate/revise drafts | Yes | Yes | Yes | Yes |
| Approve/execute Luma | Yes | No | No | No |
| Approve marketing / simulate non-email execution | Yes | Yes | No | No |
| Test Meta account identities (read only) | Yes | No | No | No |
| Test Flodesk credentials (read only) | Yes | No | No | No |
| View audit feed | Yes | Yes | No | No |

A user can have different roles in different brands. All list/detail/action endpoints scope resources to memberships; cross-brand requests return 404. Mutations validate the role inside transactions. Even a superuser must have an explicit membership. The CLI is a privileged deployment administration interface, not an API. Grant/revoke staff access promptly when responsibilities change.

## Endpoints

All paths start with /api/. JSON only for write requests; session login requires the CSRF token and cookie obtained from GET /session/csrf/. The proxy normalizes trailing slashes. The API is paginated (50 per page) for lists.

| Method + path | Purpose |
| --- | --- |
| GET session/csrf/ | Issue masked CSRF token |
| POST session/login/ | username and password; rotate session/CSRF |
| POST session/logout/ | Invalidate session |
| GET me/ | Authenticated username and brand memberships |
| GET, POST brands/:brand/events/ | List/create event (brand immutable) |
| GET, PUT events/:uuid/ | Read/edit whole event; PUT requires expected_version |
| POST events/:uuid/archive/ | Soft archive, requires expected_version |
| POST events/:uuid/email-ai/ | Owner-only AI Flodesk draft creation: expected_event_version, provider, model |
| GET brands/:brand/ai/ | Current owner connection flags and account label only |
| POST brands/:brand/ai/models/ | Owner-only authorized model list (empty JSON body) |
| POST brands/:brand/ai/disconnect/ | Owner-only local disconnect and attempted remote revocation |
| GET, PUT brands/:brand/drafting-settings/ | Brand prompt/model/default-provider settings; PUT owner-only with expected_version and all settings fields |
| POST events/:uuid/prepare/ | expected_event_version + channels array + optional mode (default/template/api); batched pending drafts |
| POST events/:uuid/generate/ | Legacy explicit template generation: expected_event_version + channels array |
| GET brands/:brand/drafts/ | List current and historical non-archived event drafts |
| GET, PUT drafts/:uuid/ | Read/revise: expected_version, content, scheduled_at (ISO timezone-aware or null), email_subject (required for Flodesk only) |
| POST drafts/:uuid/review/ | expected_version, decision (approve/request_revision/reject/revoke), optional feedback |
| POST drafts/:uuid/execute/ | expected_version; creates a local simulation receipt; Flodesk returns 409 |
| GET brands/:brand/meta/ | Brand-scoped configuration flags only |
| POST brands/:brand/meta/check/ | Owner-only read-only Meta identity check; empty JSON body, rate-limited |
| GET brands/:brand/flodesk/ | Brand-scoped configuration status only |
| POST brands/:brand/flodesk/check/ | Owner-only read-only connection test; empty JSON body, rate-limited |
| GET brands/:brand/audit/ | Owner/reviewer-only activity feed |

Event body: name, date (YYYY-MM-DD), start/end (same-day local times), location, price (decimal string), capacity (positive integer), description. Unknown fields (including forged actor, status, approval or brand fields) are rejected on mutations. Status codes: 400 invalid input, 403 authentication/role/CSRF failure, 404 inaccessible resource, 409 stale version or invalid transition, 429 throttle.

## Approval and execution

- Event changes increment its version and supersede/revoke outstanding drafts. Archived events preserve audit/history; executed events cannot be archived.
- The dashboard uses /prepare/ with brand settings; marketing generation defaults to ChatGPT, batches all selected new marketing channels in one inference call, and preserves deterministic Luma listings. Explicit template mode is available to drafting roles; AI modes are owner-only. Legacy /generate/ (templates) and /email-ai/ (single email) remain for API compatibility and do not consume the new settings. One active draft per event version and channel is enforced by PostgreSQL. Rejected proposals can be regenerated; old executed/rejected/superseded history is retained.
- Approval is granted only to an authenticated human role with access to the exact brand/channel. The service records a canonical snapshot of destination, content (including Flodesk subject), schedule, event details and versions, SHA-256 digest, reviewer identity and timestamp. Snapshot and receipt are not writable through the API.
- Revision increments draft version and revokes the old approval. Rejection, revision request and explicit revocation cannot execute. Luma listing content is derived from the event and cannot be separately changed.
- Execution requires current draft/event version, active receipt, current matching reviewer membership generation and authority (role changes/regrant require reapproval), matching digest, permitted executor role, and due schedule. Marketing execution waits for the current Luma version. The service uses PostgreSQL row locks (event then draft) in transactions, with unique execution constraints. Concurrent requests produce one execution receipt; no external network calls are performed.
- Activity is append-only through the API; database administrators remain trusted. No tamper-evident external archival or regulated retention policy is implemented.

## Deployment notes

Native local development binds both Django and PostgreSQL to loopback; configuration is read from the root .env with environment variable precedence. Production should use private backend networking, enforce TLS and restrict traffic to the trusted Next.js proxy. Set `DJANGO_DEBUG=false`, a high-entropy secret, explicitly allowed hosts and the HTTPS origin(s) for CSRF, and a PostgreSQL connection with TLS (prefer `sslmode=verify-full`). If a trusted TLS ingress fronts Next.js and the Django backend is private, set `BACKEND_PROXY_HTTPS=true` on Next.js and `DJANGO_TRUST_PROXY=true` only on that Django instance. Do not expose that backend directly or trust client-supplied forwarding headers. The proxy strips redirects, no-store caches API responses, forwards only required cookie/CSRF headers, and uses a server-only backend URL. Production authentication needs MFA/SSO, edge traffic rate limits, observability, credential rotation, password resets and account lifecycle procedures before live use.

Do not store real customer information in the demo, or provider secrets in the frontend/public repository. Live Luma integration, unattended AI automation, Flodesk write operations, Celery, Redis, external publication/outbox, webhook verification, real guest data, reconciliation and the full marketing dashboard migration are future work. The present engine is intentionally **simulation-only** at the code and database level.

The Flodesk channel replaces the legacy email provider. Migration 0003 supersedes unfinished legacy drafts and revokes their approval receipts while preserving executed/rejected history and immutable prior payload hashes. Migration 0004 separates the subject and body for unfinished Flodesk drafts and requires a fresh approval. Flodesk supports only a read-only owner-initiated credential check. Email generation is local and draft-only; the execute endpoint rejects Flodesk even when approved. Manual Flodesk actions cannot be blocked by this dashboard.

Meta checks use fixed HTTPS Graph API GETs with a Page-scoped token (and optional read-only User token for the linked Instagram field), bounded responses and timeouts, no redirects and sanitized errors. A check does not prove publishing permission. The API returns no tokens. Existing approval and simulation-only execution behavior is unchanged. See [setup](meta-setup.md).

See [ChatGPT setup](chatgpt-setup.md). The local authorization CLI requires owner credentials, verifies OAuth PKCE/state/nonce and signed identity, encrypts tokens, separates saved registrations and serializes refresh. Inference runs outside event locks; the service rechecks membership generation, event version, matching active connection and duplicate state before saving pending subject/body. No AI provider can approve or publish. No automatic billed fallback.

Shared drafting settings are versioned per brand (migration 0006). The server checks settings version, membership generation, current event version, active connection, and duplicate-channel state after inference; a failed or stale batch writes no drafts. AI audit entries record the provider, model and settings version. Prompts are text guidance, not publication privileges. No remote publishing is introduced.
