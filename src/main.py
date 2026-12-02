"""Run the product scoring demo using local JSON input."""
from __future__ import annotations

import json
from pathlib import Path

from scorer import score_product


ROOT = Path(__file__).resolve().parents[1]
PRODUCTS_FILE = ROOT / "data" / "products.json"


def main() -> None:
    products = json.loads(PRODUCTS_FILE.read_text(encoding="utf-8"))
    print("Amazon Telegram Deals Bot — SAMPLE MODE")
    print("No Amazon API calls or Telegram posts are made in this phase.\n")

    for product in products:
        scored = score_product(product)
        status = "PASSES STARTER FILTER" if scored["qualified"] else "DOES NOT PASS"
        print(f"{scored['name']}")
        print(f"  Price: ₹{scored['price']:,.0f} | Listed reference price: ₹{scored['original_price']:,.0f}")
        print(f"  Discount (from supplied sample fields): {scored['discount_pct']}%")
        print(f"  Rating: {scored['rating']} ({scored['reviews']} reviews)")
        print(f"  Score: {scored['score']}/100 — {status}")
        print()

    print("Reminder: all products above are fictional test fixtures, not live Amazon offers.")


if __name__ == "__main__":
    main()
