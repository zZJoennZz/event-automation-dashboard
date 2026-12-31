# ChatGPT plan email composer — local pilot

Experience Studio supports an optional local **Sign in with ChatGPT** connection for eligible users, following OpenAI's documented open-source/local plan-usage OAuth flow. It is disabled by default and gated by Django debug mode plus an explicit environment setting. Do not enable this preview on a remote production server unless you have confirmed eligibility and designed an appropriate deployment authorization flow. Plan usage draws on the authorizing user's existing allowance; ordinary OpenAI API usage remains separately billed.

## 1. Install and migrate (native Windows)

From your repository root, using the existing virtual environment:

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\backend\.venv\Scripts\python.exe backend/manage.py migrate
```

On macOS/Linux use `backend/.venv/bin/python`. Back up the database before migration. No containers are required. Keep existing Flodesk and Meta values in your private root .env.

## 2. Create the local host ID and encryption key

Run the two commands locally once:

```powershell
.\backend\.venv\Scripts\python.exe -c "import uuid; print('urn:uuid:'+str(uuid.uuid4()))"
.\backend\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Put the respective outputs in your existing private root `.env`:

```dotenv
STUDIO_CHATGPT_ENABLED=true
STUDIO_CHATGPT_HOST_ID=REPLACE_WITH_GENERATED_URN
STUDIO_AI_CREDENTIAL_KEY=REPLACE_WITH_GENERATED_FERNET_KEY
```

Preserve the stable host ID across sign-ins on the same local installation. Never share or commit the encryption key; protect the local .env, backups, database, and host. Losing the key makes saved credentials unreadable. Restart Django after modifying settings.

## 3. Connect your account

On the same computer where you use Experience Studio, run:

```powershell
.\backend\.venv\Scripts\python.exe backend/manage.py connect_chatgpt odette himaya
```

Replace `odette` with your own Experience Studio username and choose the authorized brand slug (`himaya`, `teal`, or `living`). Enter the **Experience Studio password** privately when prompted. Only the corresponding owner can authorize their personal ChatGPT plan for that brand; the integration does not replace your Django login.

The terminal command starts a short-lived loopback listener and opens the official OpenAI authorization page in your default browser. Sign in using your own ChatGPT account, select the eligible workspace, and consent to plan usage. Return to the terminal for the outcome. No raw API token or ChatGPT password is requested. If consent is denied, the previous grant remains unchanged. A local browser is required; remote forwarding is not supported by this pilot.

Repeat for each brand you want to connect. Existing registrations are reused. Use `--list` to see local registration IDs, `--account LOCAL_UUID` to reauthorize an existing registration, or `--new-account` to authorize a different ChatGPT account. The previous registration remains separate until authorization succeeds. Only one is active per membership. Use Disconnect in the Email card to attempt remote revocation and clear the active local tokens, or remove app access directly in ChatGPT settings. Disconnect does not revoke other saved registrations.

Credentials are encrypted in PostgreSQL using the private Fernet key, scoped to the owner's precise membership generation. OAuth state, nonce and PKCE are checked; ID token signature, issuer, audience and identity are verified against OpenAI JWKS; plan scopes required; rotating token refresh serialized. The app never reads existing ChatGPT conversations or stores tokens in browser storage. App-account connection is personal, not shared with other users or automated agents.

## 4. Generate the Flodesk draft

1. Sign into Experience Studio with the same owner account and choose the same brand.
2. Open **Email**. Click Refresh connection; the card should show the authorized account.
3. Select **ChatGPT subscription** in the composer provider field. Select a model from the authorized account's live model list.
4. Choose a saved event and click **Generate email draft**. Wait for the full streaming inference response. The server validates the subject and body, checks the event/version/owner again, and saves a pending draft. Review factual accuracy and edit as needed.
5. An authorized human approves the exact version. Copy approved content into Flodesk manually.

If an active email draft already exists for that event version, review or reject it before generating another; approved drafts are never silently replaced. Existing event bulk generation continues using templates. A connection or generation failure leaves no new draft; manually choose Template and retry when appropriate. No workflow enrollment, sending, subscriber writes, Flodesk remote draft creation, or Meta/Luma publishing occurs.

## 5. Optional paid API fallback

There is no automatic use of paid API credits. To explicitly offer the separate OpenAI API mode, configure `OPENAI_API_KEY` and `OPENAI_EMAIL_MODEL` in your private .env, choosing an eligible API model. Restart Django and choose **OpenAI API — separately billed** in Email; confirm the request. The normal Template option is always available. Owners alone may initiate AI inference.

## 6. Preview limitations and testing

The subscription flow uses the documented public Responses endpoint (`store:false`, `stream:true`), live model catalog, and text only. No background Responses API option, autonomous agent, tool calls or published content. If an API call fails, hits a quota, returns a malformed draft, or disconnects, no automatic fallback or retry charges are triggered. The local deployment and end-to-end real subscription eligibility must be tested by the account owner. Check ChatGPT Settings > Usage to track shared allowance and revoke access.

References: [local sign-in](https://developers.openai.com/siwc/token-sharing-open-source/sign-in), [account sessions](https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions), [models and inference](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference), [preview limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations).
