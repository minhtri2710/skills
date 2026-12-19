from ratelimit import config
from ratelimit.limiter import RateLimiter


def test_limits_are_enforced():
    limiter = RateLimiter.from_config(config.DEFAULT)
    assert limiter.limit == 100
    assert limiter.window_seconds == 60


def test_from_config_reads_burst():
    limiter = RateLimiter.from_config({"limit": 5, "window_seconds": 1, "burst": 2})
    assert limiter.burst == 2
