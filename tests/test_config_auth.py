import pytest
from pydantic import ValidationError

from pyxel import config
from pyxel.web.auth import hash_password, verify_password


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
    times = ("22:59", "23:00", "03:00", "07:59", "08:00", "12:00", "18:00")
    assert [s.brightness_at(t) for t in times] == [30, 0, 0, 0, 80, 80, 30]
    with pytest.raises(ValidationError):
        config.Settings.model_validate({"schedule": [{"start": "24:00"}]})
