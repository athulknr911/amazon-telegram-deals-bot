# Cloudflare approval webhook

This Worker receives Telegram inline-keyboard callback events, validates the Telegram webhook secret and your private Telegram user/chat IDs, and records decisions in D1.

## 1. Requirements

- A Cloudflare account with Workers and D1 enabled.
- Node.js installed locally (current LTS recommended).
- Wrangler CLI run through `npx wrangler`.
- The bot already works in your private Telegram chat and is an administrator of `@promptalchemyai`.

## 2. Create the D1 database

From Git Bash:

```bash
cd cloudflare/worker
npx wrangler login
npx wrangler d1 create amazon-deals-review
```

Cloudflare prints a database UUID. Copy it into `wrangler.toml`:

```bash
cp wrangler.toml.example wrangler.toml
notepad wrangler.toml
```

Replace `REPLACE_WITH_D1_DATABASE_ID` with the UUID. Do not commit `wrangler.toml` if you prefer to keep deployment configuration local; it contains no bot token, but it identifies your database.

## 3. Apply the database schema and deploy

```bash
npx wrangler d1 migrations apply amazon-deals-review --remote
npx wrangler deploy
```

Copy the deployed Worker URL, usually `https://amazon-deals-review.<your-subdomain>.workers.dev`.

Check it in a browser by opening `<WORKER_URL>/health`; it should return JSON with `"ok": true`.

## 4. Configure Worker secrets

Generate two random secrets locally:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Run the command twice and keep the two outputs private. Use one for `PENDING_API_SECRET` and one for `TELEGRAM_WEBHOOK_SECRET`.

Set the Worker secrets:

```bash
npx wrangler secret put TELEGRAM_BOT_TOKEN
npx wrangler secret put TELEGRAM_WEBHOOK_SECRET
npx wrangler secret put TELEGRAM_ADMIN_USER_ID
npx wrangler secret put TELEGRAM_ADMIN_CHAT_ID
npx wrangler secret put PENDING_API_SECRET
```

For both Telegram ID values, use your own numeric private Telegram ID. For a normal private bot chat, the Telegram user ID and private chat ID are normally the same; verify the `Type: private` result from `python get_telegram_chat_id.py`.

The Worker variable `TELEGRAM_CHANNEL_ID` is already set to `@promptalchemyai`. Leave `ENABLE_CHANNEL_PUBLISHING = "false"` for now. Sample records are always blocked from publication.

## 5. Configure local webhook registration values

In the repository root `.env`, add:

```dotenv
REVIEW_WORKER_URL=https://YOUR-WORKER.workers.dev
TELEGRAM_WEBHOOK_SECRET=THE_SAME_SECRET_USED_FOR_THE_WORKER
```

Register the callback webhook:

```bash
pip install -r requirements.txt
python scripts/register_telegram_webhook.py
```

This webhook is used for inline button callbacks. It replaces long polling (`getUpdates`) for this bot while active.

## 6. Configure GitHub Actions secrets

Add these repository Actions secrets:

- `REVIEW_WORKER_URL` — deployed Worker base URL, without trailing slash
- `PENDING_API_SECRET` — the same secret configured on the Worker

Keep the existing secrets:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_ADMIN_CHAT_ID`

Then run the **Sample product review previews** workflow. It sends fictional products to your private chat with Approve / Reject buttons. Reject is recorded in D1. Approve on a fictional sample is blocked and can never publish it.

## 7. Publishing safety gate

Public channel publishing is disabled by default. Do not set `ENABLE_CHANNEL_PUBLISHING = "true"` until:
1. Your Amazon Associates account confirms that `@promptalchemyai` is an acceptable declared promotional property under the current Associates Program rules.
2. You have real Creators API product data with a valid Amazon.in affiliate URL.
3. You have verified all required Amazon disclosures and price/availability display rules.

The Worker checks that the product is not sample data and that its affiliate URL belongs to Amazon.in. It records each review decision once and rejects duplicate or stale button presses.

## Troubleshooting

- `/health` returns 404: confirm the Worker URL and deployment.
- `Unauthorized webhook`: check that the local registration secret matches Worker secret `TELEGRAM_WEBHOOK_SECRET`.
- Button says unauthorized: set both Telegram ID secrets to your own numeric private chat/user ID.
- Pending API returns 401: make sure GitHub secret `PENDING_API_SECRET` matches the Worker secret exactly.
- Telegram webhook registration fails: confirm the Worker is deployed and the bot token is current.
