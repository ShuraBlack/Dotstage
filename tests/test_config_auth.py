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
