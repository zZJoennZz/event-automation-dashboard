# Meta API setup — Facebook and Instagram

The Integrations workspace supports **read-only identity verification** for an authorized brand. No posts, ads, media uploads, messages, or Facebook Events are created. The existing server approval/simulation workflow remains unchanged. A successful check means the configured identities match, not that publishing permissions were verified.

## 1. Prepare the Meta assets

- Sign in to [Meta Business Suite](https://business.facebook.com/) with authorized access to the brand's business portfolio and Facebook Page.
- For Instagram, use a professional (Business or Creator) account linked to that Page. Confirm the exact Page and Instagram account in Business Suite.
- Open [Meta for Developers](https://developers.facebook.com/apps/), create/select a business app with the appropriate Pages and Instagram API **with Facebook Login** use cases. The Instagram API with Instagram Login uses different permissions and tokens and is not supported by this adapter.
- Associate the app with your business portfolio where required, and ensure your account has an app role and sufficient Page permissions. Development mode is suitable for authorized app-role users and assets; other users/assets may require Advanced Access, App Review and business verification. Review Meta's requirements before production access.
- Use one Meta App for the three brands where permitted. Assign assets individually. Never reuse a Page token for a different Page.

## 2. Get read-only credentials

In [Graph API Explorer](https://developers.facebook.com/tools/explorer/), select your own Meta app, choose Graph API version v26.0, and generate a **User access token** with the following minimum permissions for this milestone:

- `pages_show_list` — discover Pages you administer.
- `pages_read_engagement` — read Page data.
- `instagram_basic` — if verifying a linked Instagram professional account.

Use the GET method and submit this query (without copying any results to chat or GitHub):

```text
me/accounts?fields=id,name,access_token,instagram_business_account
```

For each authorized Page, copy the Page's `id`, its own `access_token` (the **Page** access token, not the User token in the Explorer toolbar), and, if present, `instagram_business_account.id`. Instagram's linked-account lookup requires the User access token, so keep the read-only User token from the Explorer toolbar if you enable Instagram verification. If the Page list is paginated, use the Explorer to locate the correct asset. If Instagram isn't linked or the field is missing, resolve the asset access/link in Meta first. Verify token expiry and scopes in [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/); do not assume tokens last forever. Use a properly managed server credential strategy and rotation before production. Do not request publishing permissions for this read-only pilot.

## 3. Configure Experience Studio

Open the existing, private root `.env` (do not replace the existing Django or Flodesk configuration):

```dotenv
META_APP_ID=
META_APP_SECRET=
META_GRAPH_API_VERSION=v26.0
META_HIMAYA_PAGE_ID=
META_HIMAYA_PAGE_ACCESS_TOKEN=
META_HIMAYA_INSTAGRAM_ACCOUNT_ID=
META_HIMAYA_USER_ACCESS_TOKEN=
```

Use the `META_TEAL_` or `META_LIVING_` prefix for the other brands; see `.env.example`. The App ID is reserved for future authorization flows. The optional App Secret comes from the same app's Settings > Basic and enables app-secret proof on requests. Set it if Meta requires app-secret proof. The Instagram account ID and User token are both optional; set both or leave both empty for Facebook-only checks. Keep the User token read-only, rotate it when needed, and remove it when no longer needed. There is no OAuth login, refresh, or token exchange inside the dashboard yet.

Restart Django. No database migration is introduced by this Meta feature (the Flodesk migration must already be applied). Sign in as an owner, choose the brand, open **Integrations**, click **Test Meta connection**, and verify the displayed Page name/ID and Instagram handle/ID. No token is displayed or returned by the API. A configured but untested account is clearly distinguished from a verified account. If any configured account fails, the combined check fails; no automatic fallback to another account.

## 4. Future publishing (not enabled)

Meta's Facebook Page feed endpoint supports Page posts with `pages_manage_posts` and appropriate Page access. Instagram's Facebook-login publishing flow uses `instagram_content_publish` plus required dependencies and media upload/container handling. Confirm permissions and account eligibility with current Meta documentation before enabling writes. No ads permissions or spend are required for organic social drafts. Add App Review/Advanced Access where applicable, destination/media approval snapshots, durable outbox/idempotency, provider receipts, and token rotation before permitting any live publishing. Facebook Event creation is not assumed supported. Keep AI away from provider secrets and require human approval for the exact account, caption, assets and schedule before any live action.

## Official references

- [Graph API versions](https://developers.facebook.com/docs/graph-api/changelog/versions/)
- [Graph API Explorer guide](https://developers.facebook.com/docs/graph-api/guides/explorer/)
- [Meta's Instagram API collection — obtain Page tokens](https://www.postman.com/meta/instagram/request/0vuw3vk/get-access-tokens-of-pages-you-manage)
- [Page reference (linked Instagram field)](https://developers.facebook.com/docs/graph-api/reference/page/)
- [Secure Graph API requests](https://developers.facebook.com/docs/graph-api/guides/secure-requests/)
- [Page feed publishing reference](https://developers.facebook.com/docs/graph-api/reference/page/feed/)
