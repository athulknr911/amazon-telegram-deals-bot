# Cloudflare Telegram URL and approval webhook

This Worker receives private Telegram messages and inline-keyboard callbacks, validates the Telegram webhook secret and your private Telegram user/chat IDs, creates affiliate-link post drafts in D1, and records review decisions.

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

Register the Telegram message and callback webhook:

```bash
pip install -r requirements.txt
python scripts/register_telegram_webhook.py
```

This webhook subscribes to private `message` updates (so you can send an affiliate URL directly to the bot) and `callback_query` updates (Approve/Reject buttons). It replaces long polling (`getUpdates`) for this bot while active.

## 6. Configure GitHub Actions secrets

Add these repository Actions secrets:

- `REVIEW_WORKER_URL` — deployed Worker base URL, without trailing slash
- `PENDING_API_SECRET` — the same secret configured on the Worker

Keep the existing secrets:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_ADMIN_CHAT_ID`

Then run the **Sample product review previews** workflow. It sends fictional products to your private chat with Approve / Reject buttons. Reject is recorded in D1. Approve on a fictional sample is blocked and can never publish it.

## 7. Send an affiliate URL directly to the private bot

Product research uses the Brave Search Web Search API. Create a Brave Search API key from the [Brave Search API dashboard](https://brave.com/search/api/) and add it as a Cloudflare Worker secret:

```bash
cd cloudflare/worker
npx wrangler secret put BRAVE_SEARCH_API_KEY
```

Paste the key only into the Wrangler secure prompt. Do not put it in Git, `.env.example`, Telegram, or a public issue. Brave Search API is usage-metered; check the current plan and usage limits in the Brave dashboard before using it at scale.

After the secret is configured, open the bot's **private chat** and send one long SiteStripe URL from Amazon.in. You may include a product title, category, details you have checked, and an image URL you own or have permission to use:

```text
Title: Exact product name
Category: Electronics & Gadgets
Details: Two or three features you personally verified
Image URL: https://your-image-host.example/product.jpg
Affiliate URL: https://www.amazon.in/...
```

The URL must be HTTPS, use `amazon.in` or `www.amazon.in`, and include the Associates Tracking ID as a `tag=` query parameter. Send one affiliate URL per message; shortened links are not accepted. The Worker searches independent public web results, skips Amazon product pages, infers a category, and displays up to three source references. The title can be parsed from the URL path; if the link only contains an ASIN, include the exact product title for best results.

The bot sends a private research card and a post draft with **Approve & publish** / **Reject** buttons. Product highlights are short web-search excerpts; verify them at the linked sources before approval. The draft includes the Amazon URL, category, optional manually provided image, research references, and the affiliate disclosure. Prices, stock, ratings and reviews are not retrieved or added.

The image URL is optional. Use only images you own or are authorized to republish. Supplying an image URL does not establish permission to use it.

### Deploy and enable message handling

1. Pull the latest repository changes.
2. Deploy the Worker using `npx wrangler deploy`.
3. Register the Telegram webhook using `python scripts/register_telegram_webhook.py`. It must subscribe to both `message` and `callback_query` updates.

Approval publishes to the configured channel only when `ENABLE_CHANNEL_PUBLISHING=true`. The repository keeps it set to `false` by default. Do not enable channel publishing until Amazon confirms that your declared channel is an eligible promotional property and you have checked the current Associates terms. When disabled, approval saves the draft as approved-but-not-published.

## 8. Publishing safety gate

Public channel publishing is disabled by default. Do not set `ENABLE_CHANNEL_PUBLISHING = "true"` until:
1. Your Amazon Associates account confirms that `@promptalchemyai` is an acceptable declared promotional property under the current Associates Program rules.
2. You have real Creators API product data with a valid Amazon.in affiliate URL.
3. You have verified all required Amazon disclosures and price/availability display rules.

The Worker checks that the product is not sample data and that its affiliate URL belongs to Amazon.in. It records each review decision once and rejects duplicate or stale button presses.

## 9. Troubleshooting

- `/health` returns 404: confirm the Worker URL and deployment.
- `Unauthorized webhook`: check that the local registration secret matches Worker secret `TELEGRAM_WEBHOOK_SECRET`.
- Button says unauthorized or the bot ignores your URL: set both Telegram ID secrets to your own numeric private chat/user ID, redeploy the Worker, and re-register the webhook so `allowed_updates` includes `message` and `callback_query`.
- Pending API returns 401: make sure GitHub secret `PENDING_API_SECRET` matches the Worker secret exactly.
- Telegram webhook registration fails: confirm the Worker is deployed and the bot token is current.
