# Amazon India Affiliate → Telegram Deals Bot

Python starter project for searching Amazon.in through the official Creators API, evaluating products, and later sending candidates for manual Telegram approval.

## Current functionality

- Sample-data scoring: `python src/main.py`
- Amazon.in Creators API keyword search: `python src/search_amazon.py --keywords "wireless headphones"`
- Search output is saved locally to `data/live_products.json` (ignored by Git).
- No live search automatically publishes to Telegram.

## Amazon Creators API configuration

Create an approved Creators API application in Amazon Associates Central and obtain:
- Credential ID
- Credential Secret
- Credential Version
- Amazon.in Partner Tag (Associates tracking ID, usually ending in `-21`)

Copy `.env.example` to `.env` and fill these values locally. The `.env` file is ignored by Git.

Required environment variables:
- `AMAZON_CREATOR_CLIENT_ID`
- `AMAZON_CREATOR_CLIENT_SECRET`
- `AMAZON_CREDENTIAL_VERSION` (use the exact version assigned by Amazon; Amazon.in is in the EU token region, commonly version `3.2`)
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

## Run with GitHub Actions

Add these repository Actions secrets under Settings → Secrets and variables → Actions:
- `AMAZON_CREATOR_CLIENT_ID`
- `AMAZON_CREATOR_CLIENT_SECRET`
- `AMAZON_CREDENTIAL_VERSION`
- `AMAZON_PARTNER_TAG`

Then open Actions → **Amazon Creators API search** → Run workflow, enter search keywords, and run. The JSON summary is uploaded as a short-lived workflow artifact.

## Important API limitations

The current SearchItems request asks for product title, image, current offer price, savings, and availability. It does not retrieve customer rating/review totals in this implementation, and it does not provide historical price charts. Those fields must not be invented or inferred. Historical price monitoring needs a compliant source and permitted retention approach.

## Security

- This repository is public. Never commit real credentials, access tokens, `.env`, or private output files.
- Never paste credentials into chat, issues, commits, or workflow logs.
- Rotate credentials immediately if they are accidentally exposed.
- GitHub Actions secrets are used only at runtime.

## Amazon and Telegram compliance

Confirm your account's current Creators API eligibility and Amazon Associates policies before live promotion. Verify whether your intended Telegram channel is an accepted promotional property and use the required affiliate disclosure. Do not scrape Amazon product pages. Follow Amazon's current rules for price/availability display and caching.
