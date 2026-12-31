# Integration readiness

## First integrations

- **Flodesk (implemented: draft-only):** Server-side per-brand keys, owner-initiated read-only credential verification, structured subject/body in PostgreSQL, and human approval for manual copy handoff. The public API does not document arbitrary campaign draft creation; all drafts remain in Experience Studio. No live sends, contacts, segment changes, or workflow enrollment. See the README for setup.

- **Luma:** [developer docs](https://docs.luma.com/). Luma Plus access for each calendar to be integrated, calendar administrator access, separate calendar-specific credentials, paid-event payment setup, public HTTPS callback and webhook verification. Confirm current endpoints, plans, supported ticket options, event publishing visibility and host assignment before implementing; test against a non-public test event/calendar. Never use the free personal-brand calendar as a live API connection without checking entitlement.
- **OpenAI (local plan usage / optional paid API draft pilot):** [setup guide](chatgpt-setup.md). [developer portal](https://platform.openai.com/). Dedicated Experience Studio API project, billing, project-scoped service account key and spend controls. Configure brand voice, audience, tone, approved assets and instructions. Start with structured drafts, not autonomous external tools.
- **Hosting and database:** hosting project permissions, PostgreSQL and queue credentials, HTTPS domain, secret manager, authorized approver identities and backend login. Store credentials in the server environment only. Repository administrator may need to set hosting and CI secrets.

## Later integrations

- **Meta (read-only connection implemented; publishing future work):** [Setup guide](meta-setup.md). [developer portal](https://developers.facebook.com/). Business Portfolio and Page administrator, Instagram professional profile, developer app, appropriate OAuth permissions and review as required. Verify publishing support per channel and do not assume Facebook Event creation is supported.
- **Flodesk (future capabilities):** [API docs](https://developers.flodesk.com/) and [API key setup](https://help.flodesk.com/en/articles/4477889-about-api-keys). Paid account access, a dedicated private integration API key per connected account, approved sender, templates, brand-specific opted-in segment IDs and existing workflow IDs. Documented API operations include subscriber/segment management and enrollment in existing workflows. Do not assume arbitrary broadcast creation or sending is supported; use human-approved draft handoff in Flodesk where necessary. Workflow enrollment or a segment change may start email delivery, so review the exact recipient segment, content and workflow before authorization. Registration is not marketing consent; preserve opt-outs, never auto-resubscribe. If brands share an account, keep segment/workflow mapping separate per brand.
- **Shopify:** [developer dashboard](https://dev.shopify.com/). Himaya Garden and Celebrity Cake Studio store app credentials, minimum needed content/media scopes; verify unpublished pages and publication APIs.
- **Google:** [Cloud console](https://console.cloud.google.com/). OAuth consent configuration; Calendar, Sheets, Analytics Data, Search Console and Business Profile access as required.
- **Streak and ads:** deferred; authorize any advertising spend separately.

## Approval contract

Server must independently authenticate the human reviewer and record the immutable event version, draft version, destination, exact content, media, audience, schedule, timestamp and reviewer identity. Review or edit cannot be conflated with execute. Revoke pending approvals on changes, reject stale schedules, lock transitions in a transaction, record provider receipts, enforce retries/idempotency, and protect against repeated or out-of-order webhook events. AI has no write access to publication credentials. Luma-native actions outside the dashboard need operational governance; they cannot be blocked by our internal approval system.

Live Flodesk and Meta credentials have not been verified yet; other entries are planning documentation. Never share credentials in chat.
