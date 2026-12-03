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

## Automated India product-trend discovery

The **India product trend digest** workflow can be run manually with a category selection or automatically four times per day:

- 09:00 IST
- 13:00 IST
- 17:00 IST
- 21:00 IST

The scheduled runs search **all categories**. A manual GitHub Actions run lets you select one:
- Electronics & Gadgets
- Fashion & Clothing
- Shoes & Accessories
- Home & Kitchen Products
- All categories — I love good deals!

The workflow reads Google's public India Trending Now RSS feed, then matches trend titles against product-related terms in those categories. Each matching trend is saved in the Cloudflare D1 review queue and sent to the private Telegram chat with **Approve idea** and **Reject idea** buttons. Repeated matching titles on the same India calendar day are deduplicated.

Approval means **save this trend idea for manual product research**. It does not approve an Amazon listing, create an affiliate link, or publish a public Telegram post. A trend is a search-interest signal, not proof of product demand, sales, stock, price, or a deal. The workflow does not scrape Amazon or fetch Amazon product listings.

Required GitHub Actions secrets:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_ADMIN_CHAT_ID`
- `REVIEW_WORKER_URL`
- `PENDING_API_SECRET`

After approval, verify a real product yourself on Amazon.in, create a tagged link using SiteStripe, and submit the actual product with `python src/submit_manual_product.py` for a separate private review. Public channel publishing stays disabled until Amazon confirms that your exact Telegram channel is an eligible promotional property.


## Product research configuration

The Cloudflare Worker uses Brave Search Web Search to find public, non-Amazon sources for a product title or ASIN parsed from your SiteStripe URL. Configure the key as a Worker secret:

```bash
cd cloudflare/worker
npx wrangler secret put BRAVE_SEARCH_API_KEY
```

Create the key in the [Brave Search API dashboard](https://brave.com/search/api/). Search API usage is metered; check the plan and current usage pricing in your Brave dashboard. The Worker does not scrape Amazon product pages. It records the input product URL, category, up to three independent research sources, and an optional image URL you provide. It never retrieves prices, availability, ratings, or review counts.

You may send these optional fields with the link: `Title:`, `Category:`, `Details:`, and `Image URL:`. Use image files you own or are permitted to republish. Approval publishes to the channel only after `ENABLE_CHANNEL_PUBLISHING=true`; this remains `false` until your channel's promotional-property eligibility is confirmed.
## Send an Amazon.in affiliate URL directly to Telegram

You can now send a long Amazon.in SiteStripe URL to the bot's **private chat**. The Cloudflare Worker saves a review item and replies with a post draft and **Approve draft / Reject draft** buttons.

For a URL whose path includes a readable product title, the bot uses that title. For a URL without a readable title, send the product name too. You can include details you personally checked:

```text
Title: Exact product name
Details: Two or three features you personally verified
Affiliate URL: https://www.amazon.in/...
```

The URL must be HTTPS, use `amazon.in` or `www.amazon.in`, and include the SiteStripe Tracking ID as a `tag=` query parameter. Send one long URL per message; shortened `amzn.to` links are not supported.

**Important research limitation:** the bot does not scrape Amazon pages and does not automatically verify product specifications, prices, availability, ratings, or reviews. It creates a Google search link for the exact product title and builds neutral draft wording using the title in the link plus any details you supply. Verify all claims yourself before using the copy. No product facts are invented.

### Enable direct URL messages

From Git Bash in your project folder:

```bash
git pull --ff-only origin main
cd cloudflare/worker
npx wrangler deploy
cd ../..
python scripts/register_telegram_webhook.py
```

The webhook registration script subscribes to both Telegram messages and approval-button callbacks. Required local `.env` values are `TELEGRAM_BOT_TOKEN`, `REVIEW_WORKER_URL`, and `TELEGRAM_WEBHOOK_SECRET`. Worker secrets for the bot token, webhook secret, and admin user/chat IDs must already be configured.

Approval only saves the draft as approved-but-not-published. Public Telegram channel publishing remains disabled unless Amazon confirms your exact Telegram channel is an eligible promotional property.

## Manual Amazon.in product review (no Creators API required)

When your Associates account and promotional property are eligible, you can submit an individual product manually using a long affiliate URL generated by Amazon SiteStripe. This is separate from Creators API access.

1. Sign in to Amazon.in with your Associates account.
2. Open the product page and use SiteStripe → Get Link → Text.
3. Copy the **long** Amazon.in link and confirm the selected Tracking ID is your intended tag.
4. From the repository root, run:

   ```bash
   python src/submit_manual_product.py
   ```

5. Enter the product title, SiteStripe URL, and your own short original note when prompted.
6. Review the private Telegram preview and choose Approve or Reject.

The script requires these local `.env` entries:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_ADMIN_CHAT_ID`
- `REVIEW_WORKER_URL`
- `PENDING_API_SECRET` (must match the Cloudflare Worker secret)
- `AMAZON_PARTNER_TAG` (must match the tag embedded in the SiteStripe URL)

The script intentionally accepts only a long HTTPS `amazon.in` / `www.amazon.in` URL with the configured `tag` parameter. It does not scrape Amazon pages, copy product images, or ask you to enter prices, ratings, or customer-review counts. Write original notes and avoid unverified claims.

Each preview includes an affiliate disclosure and private Approve/Reject buttons. With `ENABLE_CHANNEL_PUBLISHING=false`, pressing Approve only records the decision as approved-but-waiting; it does **not** publish publicly.

**Amazon India promotional-property restriction:** Amazon's current Associates help page lists Facebook, Instagram, X/Twitter, YouTube, TikTok and Twitch as accepted social networks; Telegram is not listed. Do not enable public Telegram-channel publishing unless Amazon confirms in writing that your exact channel URL is an eligible promotional property. See:
- https://affiliate-program.amazon.in/help/node/topic/G8TW5AE9XL2VX9VM
- https://affiliate-program.amazon.in/help/node/topic/GPXFHVYZMTGPUMPE
- https://affiliate-program.amazon.in/help/operating/linking

Never manually display Amazon product prices, availability, ratings, or customer reviews from product pages. Follow the Associates linking and Product Advertising Content rules for any data you display.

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
