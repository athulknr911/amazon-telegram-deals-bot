# Amazon India Affiliate → Telegram Deals Bot

Starter project for discovering and scoring product offers, sending them for manual review, and publishing approved offers to a Telegram channel.

## Current phase: sample-data scoring only

This repository currently uses fictional sample products in `data/products.json`. It does not access Amazon, claim real price history, or post to Telegram.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
python src/main.py
```

On Windows PowerShell, activate with `.venv\\Scripts\\Activate.ps1`.

## GitHub Actions

The workflow `.github/workflows/product-discovery.yml` can be run manually from the Actions tab and is scheduled for 09:00 and 18:00 India Standard Time (UTC+05:30). Scheduled runs can be delayed by GitHub.

## Scoring

The starter heuristic considers rating, review count, supplied discount percentage, and a simple value proxy. It is a configurable filter—not a guarantee of quality or genuine savings. Historical price trend will be added only after a compliant price-data source and retention rules are confirmed.

## Security

- Never commit tokens, API keys, passwords, or `.env` files.
- Add credentials only as GitHub Actions repository secrets when needed.
- This is a public repository; all committed code and data are publicly visible.

## Amazon and Telegram compliance

Before using live product data or affiliate links, confirm current Amazon Associates / Creators API rules, account eligibility, required disclosures, price display freshness, and whether the intended Telegram promotion channel is accepted under the applicable program terms. Do not scrape Amazon product pages.
