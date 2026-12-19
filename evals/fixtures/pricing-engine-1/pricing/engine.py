"""Pricing engine. Prices a cart for a customer; used by checkout, quotes and invoices.

Known quirks that callers rely on (do not change without a migration):
- money is float dollars internally and rounded with round() at the very end (banker's rounding)
- the volume tier is chosen by the quantity BEFORE free items are removed
- coupons apply after tier discounts but before tax; percentage coupons cap at 50%
- tax is computed per line, then summed (not on the total)
- a negative total is clamped to 0.0 but tax is still charged on the unclamped lines
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pricing.tiers import TIERS
from pricing.tax import TAX_RATES


@dataclass
class Line:
    sku: str
    unit_price: float
    qty: int
    category: str = "general"
    free_qty: int = 0


@dataclass
class Cart:
    region: str
    lines: list[Line] = field(default_factory=list)
    coupon: dict | None = None
    customer_tier: str = "standard"


def _tier_discount(qty: int) -> float:
    rate = 0.0
    for threshold, pct in TIERS:
        if qty >= threshold:
            rate = pct
    return rate


def _line_subtotal(line: Line) -> float:
    rate = _tier_discount(line.qty)  # quirk: uses qty including free items
    paid = max(line.qty - line.free_qty, 0)
    return paid * line.unit_price * (1 - rate)


def _apply_coupon(subtotal: float, coupon: dict | None) -> float:
    if not coupon:
        return subtotal
    if coupon["kind"] == "percent":
        pct = min(coupon["value"], 50) / 100.0
        return subtotal * (1 - pct)
    if coupon["kind"] == "fixed":
        return subtotal - coupon["value"]
    raise ValueError("unknown coupon kind: %r" % coupon["kind"])


def _line_tax(line: Line, amount: float, region: str) -> float:
    rates = TAX_RATES.get(region, TAX_RATES["default"])
    return amount * rates.get(line.category, rates["general"])


def price(cart: Cart) -> dict:
    lines = [(l, _line_subtotal(l)) for l in cart.lines]
    subtotal = sum(a for _, a in lines)
    discounted = _apply_coupon(subtotal, cart.coupon)
    share = (discounted / subtotal) if subtotal else 0.0
    tax = sum(_line_tax(l, a * share, cart.region) for l, a in lines)
    if cart.customer_tier == "wholesale":
        tax = 0.0
    total = max(discounted, 0.0) + tax
    return {"subtotal": round(subtotal, 2), "discounted": round(discounted, 2), "tax": round(tax, 2), "total": round(total, 2)}
