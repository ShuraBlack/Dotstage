import time

import pytest
from pydantic import ValidationError

from dotstage import config
from dotstage.web.auth import hash_password, verify_password


def test_set_value_and_save(tmp_path):
    s = config.set_value(config.Settings(), "matrix.rows", "16")
    s = config.set_value(s, "matrix.hardware_mapping", "adafruit-hat")
    config.save(tmp_path, s)
    loaded = config.load(tmp_path)
    assert loaded.matrix.rows == 16 and loaded.matrix.hardware_mapping == "adafruit-hat"
    with pytest.raises(ValidationError):
        config.set_value(s, "matrix.rows", "many")
    with pytest.raises(KeyError):
        config.set_value(s, "matrix.nope", "1")


def test_password_hash():
    stored = hash_password("secret123")
    assert verify_password("secret123", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("secret123", "garbage")


def test_schedule_brightness_windows():
    s = config.Settings.model_validate({"matrix": {"brightness": 80}, "schedule": [
        {"start": "23:00", "end": "08:00", "brightness": 0},
        {"start": "18:00", "end": "23:00", "brightness": 30},
    ]})
    def at(hhmm, day="2026-12-07"):  # a Monday
        return time.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M")

    times = ("22:59", "23:00", "03:00", "07:59", "08:00", "12:00", "18:00")
    assert [s.brightness_at(at(t)) for t in times] == [30, 0, 0, 0, 80, 80, 30]
    with pytest.raises(ValidationError):
        config.Settings.model_validate({"schedule": [{"start": "24:00"}]})
    with pytest.raises(ValidationError):
        config.Settings.model_validate({"schedule": [{"days": [7]}]})

    weekend = config.TimeWindow(start="23:00", end="10:00", days=[4, 5])  # Fri + Sat nights
    assert weekend.active(at("23:30", "2026-12-11"))  # Friday evening
    assert weekend.active(at("09:00", "2026-12-12"))  # Saturday morning, still Friday night
    assert weekend.active(at("09:00", "2026-12-13"))  # Sunday morning, still Saturday night
    assert not weekend.active(at("09:00", "2026-12-14"))  # Monday morning, Sunday night
    assert not weekend.active(at("23:30", "2026-12-13"))  # Sunday evening
