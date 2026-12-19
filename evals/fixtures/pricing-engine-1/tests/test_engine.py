from pricing.engine import Cart, Line, price


def test_tier_uses_quantity_including_free_items():
    cart = Cart("default", [Line("A", 10.0, 10, free_qty=1)])
    assert price(cart)["subtotal"] == 85.5


def test_percent_coupon_capped_at_fifty():
    cart = Cart("default", [Line("A", 10.0, 1)], coupon={"kind": "percent", "value": 80})
    assert price(cart)["discounted"] == 5.0


def test_negative_total_clamped_but_taxed():
    cart = Cart("default", [Line("A", 10.0, 1)], coupon={"kind": "fixed", "value": 15})
    assert price(cart)["total"] == 0.0
