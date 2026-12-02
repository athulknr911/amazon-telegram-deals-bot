# Amazon India Affiliate → Telegram Deals Bot

Python project for searching Amazon.in through the official Creators API, evaluating products, and sending candidates to Telegram for manual approval before publishing.

## Current functionality

- Sample-data scoring: `python src/main.py`
- Amazon.in Creators API keyword search: `python src/search_amazon.py --keywords "wireless headphones"`
- Telegram Chat ID lookup: `python get_telegram_chat_id.py`
- Telegram private-chat test: `python src/send_telegram_test.py`
- GitHub Actions workflow: Actions → **Telegram connection test**
- Live Amazon search output is saved to `data/live_products.json` locally or as a short-lived GitHub Actions artifact.
- A product search does not automatically publish to Telegram.

## Telegram bot setup (Windows Git Bash)

1. Create a bot using [@BotFather](https://t.me/BotFather).
2. If the token was ever pasted into a chat, issue a new token with BotFather before using it.
3. Copy `.env.example` to `.env`:
   
   ```bash
   cp .env.example .env
   ```

4. Open `.env` locally and enter your new Telegram bot token:

   ```dotenv
   TELEGRAM_BOT_TOKEN=your_new_bot_token
   TELEGRAM_CHAT_ID=
   ```

5. Open the bot in Telegram and send `/start`.
6. Find the chat ID:

   ```bash
   python get_telegram_chat_id.py
   ```

7. Copy the private chat ID printed by the script into `TELEGRAM_CHAT_ID` in your local `.env`.
8. Test the bot:

   ```bash
   python src/send_telegram_test.py
   ```

The lookup tool checks whether a webhook is configured. Telegram does not allow `getUpdates` polling while a webhook is active. The tool does not remove or modify an existing webhook.

## GitHub Actions Telegram setup

### Private sample review preview workflow

The sample preview workflow sends fictional sample products to your private Telegram chat with inline **Approve** and **Reject** buttons. The buttons are handled by the Cloudflare Worker in `cloudflare/worker`; this Worker must be deployed and the Telegram webhook registered first.

Follow `cloudflare/worker/README.md` to create the D1 database, deploy the Worker, configure secrets, and register the webhook.

Add these repository Actions secrets:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_ADMIN_CHAT_ID` (your private numeric Telegram chat ID)
- `REVIEW_WORKER_URL` (deployed Worker base URL, no trailing slash)
- `PENDING_API_SECRET` (same value configured as a Worker secret)

Run Actions → **Sample product review previews** → Run workflow. The existing `TELEGRAM_CHAT_ID` can remain set to your public channel username `@promptalchemyai`. Sample records are marked test-only and can never be published.


In GitHub → Settings → Secrets and variables → Actions, add:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Then open Actions → **Telegram connection test** → Run workflow. This sends a test message to the configured chat; it does not publish products.

## Amazon Creators API configuration

Create an approved Creators API application in Amazon Associates Central and obtain:
- Credential ID
- Credential Secret
- Credential Version
- Amazon.in Partner Tag (Associates tracking ID, usually ending in `-21`)

Add these as local `.env` values or GitHub Actions secrets:

- `AMAZON_CREATOR_CLIENT_ID`
- `AMAZON_CREATOR_CLIENT_SECRET`
- `AMAZON_CREDENTIAL_VERSION` (use the exact version assigned by Amazon)
- `AMAZON_PARTNER_TAG`
- `AMAZON_MARKETPLACE=www.amazon.in`

The client uses OAuth 2.0 and the official Creators API `SearchItems` endpoint. It does not use deprecated PA-API 5.0 credentials.

## Run locally (Windows Git Bash)

```bash
python -m venv venv
source venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env locally and enter your own credentials
python src/search_amazon.py --keywords "wireless headphones"
```

On Ubuntu/WSL2 activate with `source venv/bin/activate`. On Windows PowerShell use `venv\\Scripts\\Activate.ps1`.

## Run Amazon search with GitHub Actions

Add the four Amazon secrets above, then open Actions → **Amazon Creators API search** → Run workflow, enter search keywords, and run.

## Important API limitations

The current SearchItems request asks for product title, image, current offer price, savings, and availability. It does not retrieve customer rating/review totals in this implementation, and it does not provide historical price charts. Those fields must not be invented or inferred. Historical price monitoring needs a compliant source and permitted retention approach.

## Security

- This repository is public. Never commit real credentials, access tokens, `.env`, or private output files.
- Never paste credentials into chat, issues, commits, or workflow logs.
- Rotate credentials immediately if they are accidentally exposed.
- GitHub Actions secrets are used only at runtime.
- The `.env` file is ignored by Git.

## Amazon and Telegram compliance

Confirm your account's current Creators API eligibility and Amazon Associates policies before live promotion. Verify whether your intended Telegram channel is an accepted promotional property and use the required affiliate disclosure. Do not scrape Amazon product pages. Follow Amazon's current rules for price/availability display and caching.
