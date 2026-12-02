"""Transparent starter scoring model for testing with sample product data.

Scores are heuristic filters, not guarantees of product quality or deal value.
Historical price trend is deliberately excluded until a compliant source is connected.
"""
from __future__ import annotations

from typing import Any


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(value, upper))


def score_product(product: dict[str, Any]) -> dict[str, Any]:
    required = ("price", "original_price", "rating", "reviews")
    missing = [field for field in required if field not in product]
    if missing:
        raise ValueError(f"Missing required product fields: {', '.join(missing)}")

    price = float(product["price"])
    original_price = float(product["original_price"])
    rating = float(product["rating"])
    reviews = int(product["reviews"])

    if price <= 0 or original_price <= 0:
        raise ValueError("Price values must be greater than zero.")
    if not 0 <= rating <= 5 or reviews < 0:
        raise ValueError("Rating must be 0–5 and reviews cannot be negative.")

    discount_pct = max(0.0, (original_price - price) / original_price * 100)

    # Starter weights: rating 30, review volume 20, discount 30, price-to-value proxy 20.
    rating_points = _clamp(rating / 5 * 30, 0, 30)
    review_points = _clamp(reviews / 1000 * 20, 0, 20)
    discount_points = _clamp(discount_pct / 50 * 30, 0, 30)
    value_points = 20 if discount_pct >= 30 else 15 if discount_pct >= 15 else 8 if discount_pct > 0 else 0

    total = round(rating_points + review_points + discount_points + value_points)
    result = dict(product)
    result.update({
        "discount_pct": round(discount_pct, 1),
        "score": total,
        "score_components": {
            "rating": round(rating_points, 1),
            "reviews": round(review_points, 1),
            "discount": round(discount_points, 1),
            "value_proxy": round(value_points, 1),
        },
        "qualified": rating >= 4.0 and reviews >= 100 and discount_pct >= 15 and total >= 65,
    })
    return result
