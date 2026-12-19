"""Volume tiers. A line gets the discount of the highest threshold its quantity reaches.
Thresholds are inclusive and must stay sorted ascending; engine._tier_discount relies on the order."""

# (minimum quantity, discount)
TIERS = [(1, 0.0), (10, 0.05), (50, 0.10), (200, 0.15)]
