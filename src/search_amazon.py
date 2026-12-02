"""Search live Amazon.in product listings using Creators API."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from amazon_creators_api import AmazonCreatorsAPI, CreatorsAPIError


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_FILE = ROOT / "data" / "live_products.json"


def normalize_item(item: dict[str, Any]) -> dict[str, Any]:
    title = item.get("itemInfo", {}).get("title", {}).get("displayValue", "Title unavailable")
    image = (
        item.get("images", {}).get("primary", {}).get("medium", {}).get("url")
        or item.get("images", {}).get("primary", {}).get("small", {}).get("url")
    )
    listings = item.get("offersV2", {}).get("listings", []) or []
    listing = listings[0] if listings else {}
    price = listing.get("price", {}).get("money", {})
    saving_basis = listing.get("price", {}).get("savingBasis", {}).get("money", {})
    savings = listing.get("price", {}).get("savings", {})

    return {
        "asin": item.get("asin"),
        "name": title,
        "price_amount": price.get("amount"),
        "price_display": price.get("displayAmount"),
        "currency": price.get("currency"),
        "reference_price_amount": saving_basis.get("amount"),
        "savings_percentage": savings.get("percentage"),
        "image_url": image,
        "affiliate_url": item.get("detailPageURL"),
        "availability": listing.get("availability", {}).get("type"),
        "source": "Amazon Creators API",
        # SearchItems resources used here do not request customer rating/review totals.
        "rating": None,
        "reviews": None,
    }


def main() -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Search Amazon.in using Creators API.")
    parser.add_argument(
        "--keywords",
        default=os.getenv("AMAZON_SEARCH_KEYWORDS", "wireless headphones"),
        help="Search phrase (default: AMAZON_SEARCH_KEYWORDS or wireless headphones)",
    )
    parser.add_argument("--count", type=int, default=10, help="Number of results (1–10)")
    args = parser.parse_args()

    try:
        client = AmazonCreatorsAPI()
        items = client.search_items(args.keywords, item_count=args.count)
    except CreatorsAPIError as exc:
        print(f"Amazon API error: {exc}", file=sys.stderr)
        return 1

    products = [normalize_item(item) for item in items]
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(products, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Amazon.in search: {args.keywords}")
    print(f"Products returned: {len(products)}")
    for product in products:
        print(f"\n{product['name']}")
        print(f"  ASIN: {product['asin']}")
        print(f"  Current price: {product['price_display'] or 'Not returned'}")
        print(f"  Savings: {product['savings_percentage'] if product['savings_percentage'] is not None else 'Not returned'}%")
        print(f"  Affiliate URL: {product['affiliate_url'] or 'Not returned'}")
        print("  Rating/review count: Not returned by this request.")
    print(f"\nSaved API response summary to {OUTPUT_FILE.relative_to(ROOT)}")
    print("This search does not publish to Telegram.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
