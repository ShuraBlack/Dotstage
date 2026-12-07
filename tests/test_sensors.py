import asyncio
import json
import struct
import sys
import threading
from pathlib import Path

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods_builtin import sensors
from dotstage.mods_builtin.sensors import (
    Presence,
    brightness_for,
    calibration,
    climate,
    compensate,
    lux,
)
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# Bosch BMP280 datasheet, 3.12 (same temperature/pressure formulas as the BME280)
T = (27504, 26435, -1000)
P = (36477, -10685, 3024, 2855, 140, -7, 15500, -14600, 6000)
H = (75, 362, 0, 313, 50, 30)  # typical BME280 trimming values


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["sensors"].loaded, app.mods.mods["sensors"].error
    return app


def test_bosch_datasheet_example():
    temp, pa, rh = compensate(519888, 415148, None, T, P)
    assert temp == pytest.approx(25.08, abs=0.005)
    assert pa == pytest.approx(100653.27, abs=0.02)
    assert rh is None


def humidity_int32(adc_h: int, t_fine: int, h: tuple) -> float:
    """Bosch's fixed-point formula (BME280 datasheet 4.2.3), as an independent reference."""
    h1, h2, h3, h4, h5, h6 = h
    v = t_fine - 76800
    v = ((((adc_h << 14) - (h4 << 20) - (h5 * v)) + 16384) >> 15) * (
        ((((((v * h6) >> 10) * (((v * h3) >> 11) + 32768)) >> 10) + 2097152) * h2 + 8192) >> 14)
    v -= ((((v >> 15) * (v >> 15)) >> 7) * h1) >> 4
    return min(max(v, 0), 419430400) / 4096 / 1024


@pytest.mark.parametrize("adc_h", [22000, 26000, 30000, 34000, 38000])
def test_humidity_matches_fixed_point_formula(adc_h):
    rh = compensate(519888, 415148, adc_h, T, P, H)[2]  # t_fine 128422
    assert 0 < rh < 100
    assert rh == pytest.approx(humidity_int32(adc_h, 128422, H), abs=0.01)


def test_humidity_is_clamped():
    assert compensate(519888, 415148, 16000, T, P, H)[2] == 0
    assert compensate(519888, 415148, 44000, T, P, H)[2] == 100


def test_calibration_registers():
    a = struct.pack("<HhhHhhhhhhhh", *T, *P) + b"\x00" + bytes([75])
    h = struct.pack("<hB", 362, 0) + bytes([0x13, 0x39, 0x03, 30])  # H4 = 0x13 << 4 | 0x9, H5 = 0x03 << 4 | 0x3
    assert calibration(a, h) == (T, P, (75, 362, 0, 313, 51, 30))
    neg = struct.pack("<hB", 362, 0) + bytes([0xFF, 0x0F, 0xFF, 0xF6])  # signed H4, H5, H6
    assert calibration(a, neg)[2][3:] == (-1, -16, -10)
    assert calibration(a, None) == (T, P, None)


def test_climate_offset_and_altitude():
    assert climate(21.04, 101325, None) == {"temp": 21.0, "pressure": 1013.2}
    assert climate(20, 95461, None, altitude=500)["pressure"] == pytest.approx(1013.25, abs=0.1)
    out = climate(25, 100000, 40, temp_offset=-3)
    assert out["temp"] == 22 and 47 < out["humidity"] < 49  # same water, cooler air: higher RH
    assert climate(25, 100000, 99, temp_offset=-5)["humidity"] == 100


def test_bh1750_conversion():
    assert lux(bytes([0x01, 0x2C])) == 250  # 300 counts / 1.2
    assert lux(bytes([0xFF, 0xFF])) == pytest.approx(54612.5)


def test_lux_to_brightness():
    args = (1, 400, 10, 100)
    assert brightness_for(50, 0.2, *args) == 10
    assert brightness_for(50, 5000, *args) == 100
    assert brightness_for(10, 20, *args) == 55  # log scale: 20 lx is halfway between 1 and 400
    assert brightness_for(55, 20, *args) is None
    assert brightness_for(57, 20, *args) is None  # within the hysteresis
    assert brightness_for(60, 20, *args) == 55
    assert brightness_for(12, 0.5, *args) == 10  # the ends are always reached
    assert brightness_for(0, 400, *args) is None  # an off display stays off


def test_light_sensor_validation(app):
    cls = SERVICE_TYPES["light_sensor"]
    with pytest.raises(ValidationError):
        cls(id="light", brightness_min=0)  # light never turns the display off
    with pytest.raises(ValidationError):
        cls(id="light", lux_min=100, lux_max=50)
    with pytest.raises(ValidationError):
        cls(id="light", brightness_min=80, brightness_max=40)


class FakeApi:
    def __init__(self, brightness=80):
        self.brightness = brightness
        self.scheduled_brightness = 80

    def set_brightness(self, value):
        self.brightness = value


def test_motion_timeout_and_restore():
    api = FakeApi()
    p = Presence(api, 600)
    p.step(False, 0)
    p.step(False, 599)
    assert api.brightness == 80
    p.step(False, 600)
    assert api.brightness == 0
    p.step(False, 900)
    p.step(True, 901)
    assert api.brightness == 80 and p.motion and p.last_motion
    p.step(False, 1500)
    assert api.brightness == 80  # the countdown starts again at the motion
    p.step(False, 1501)
    assert api.brightness == 0
    p.release()
    assert api.brightness == 80


def test_motion_respects_manual_off():
    api = FakeApi()
    p = Presence(api, 600)
    p.step(False, 0)
    api.brightness = 0  # turned off in the web UI
    p.step(False, 1000)
    p.step(True, 1001)
    assert api.brightness == 0
    p.release()
    assert api.brightness == 0


def test_motion_switched_on_elsewhere():
    api = FakeApi()
    p = Presence(api, 600)
    p.step(False, 0)
    p.step(False, 600)
    api.brightness = 30  # back on by hand or schedule: not ours to restore, new countdown
    p.step(False, 610)
    p.step(False, 1209)
    assert api.brightness == 30
    p.step(False, 1210)
    assert api.brightness == 0
    p.step(True, 1300)
    assert api.brightness == 30


def test_motion_keeps_scheduled_night_off():
    api = FakeApi()
    p = Presence(api, 600)
    p.step(False, 0)
    p.step(False, 600)  # off by us at 80
    api.scheduled_brightness = 0  # night window began meanwhile
    p.step(True, 700)
    assert api.brightness == 0


def test_motion_follows_schedule_change():
    api = FakeApi()
    p = Presence(api, 600)
    p.step(False, 0)
    p.step(False, 600)  # off by us at 80
    api.scheduled_brightness = 20  # a dimmed window began meanwhile: its value, not the old 80
    p.step(True, 700)
    assert api.brightness == 20


def test_motion_service_thread(app, monkeypatch):
    svc = SERVICE_TYPES["motion"](id="motion", gpio_pin=19)
    mod = sys.modules[type(svc).__module__]  # the copy the mod loader imported
    reads, closed = threading.Event(), threading.Event()
    monkeypatch.setattr(mod, "POLL", 0.01)
    monkeypatch.setattr(mod, "open_pin", lambda pin: (lambda: reads.set() or True, closed.set))
    app.services.services = {"motion": svc}
    out = asyncio.run(svc.fetch())
    assert reads.wait(2) and set(out) == {"motion", "last_motion"}
    assert asyncio.run(svc.fetch())["motion"] is True
    app.services.services = {}  # deleted: the watcher stops and frees the pin
    assert closed.wait(2)


def test_templates_render(app):
    data = json.loads((Path(sensors.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            scene = app.scenes.parse_dict(app.templates_for(size, lang)["sensors/climate"])
            scene.tick(0, Context(data=data), size)
            assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["sensors/climate"]["name"] == "Raumklima"
