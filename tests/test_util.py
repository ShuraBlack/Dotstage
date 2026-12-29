import time

from dotstage.util import basic_auth, clock, epoch, price_level


def test_times():
    assert epoch("1970-01-01T01:00:00Z") == 3600
    assert epoch(None) is None and epoch("soon") is None
    now = time.mktime((2026, 12, 11, 14, 0, 0, 0, 0, -1))
    assert clock(now + 3600, now) == "15:00" and clock(now + 86400, now) == "12.12. 14:00" and clock(None, now) == ""


def test_price_level_and_auth():
    assert [price_level(p, 0, 30) for p in (10, 11, 20)] == ["cheap", "normal", "expensive"]
    assert basic_auth("Aladdin", "open sesame") == {"Authorization": "Basic QWxhZGRpbjpvcGVuIHNlc2FtZQ=="}
