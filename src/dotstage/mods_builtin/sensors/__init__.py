"""Sensors wired to the Pi, read without extra packages (I²C through /dev/i2c-N).

bme280: temp (°C), humidity (%, BME280 only) and pressure (hPa) from a Bosch BME280 or BMP280.
light_sensor: lux from a BH1750; optionally sets the matrix brightness from it.
motion: motion (bool) and last_motion ("HH:MM") from a PIR sensor on a GPIO pin; turns the display
off after some minutes without motion and back on at the next one.
"""

from __future__ import annotations

import asyncio
import math
import os
import struct
import threading
import time
from typing import Any, ClassVar, Literal, Self

from pydantic import Field, PrivateAttr, model_validator

I2C_SLAVE = 0x0703  # ioctl from linux/i2c-dev.h
CHIPS = {0x60: "BME280", 0x56: "BMP280", 0x57: "BMP280", 0x58: "BMP280"}
STEP = 3  # brightness points; smaller changes are sensor noise and would flicker
POLL = 0.5  # seconds between two reads of the PIR pin
_pins: dict[int, threading.Thread] = {}  # GPIO pin -> its watcher thread


class I2C:
    """One device on /dev/i2c-<bus>."""

    def __init__(self, bus: int, addr: int):
        try:
            import fcntl
        except ImportError:
            raise RuntimeError("I²C needs Linux (a Raspberry Pi)") from None
        try:
            self.fd = os.open(f"/dev/i2c-{bus}", os.O_RDWR)
        except OSError as exc:
            raise RuntimeError(f"cannot open /dev/i2c-{bus}: {exc.strerror} (turn I²C on with raspi-config; "
                               "the user dotstage needs the group i2c)") from None
        self.addr = addr
        fcntl.ioctl(self.fd, I2C_SLAVE, addr)

    def write(self, *data: int) -> None:
        try:
            os.write(self.fd, bytes(data))
        except OSError as exc:  # errno 121 (remote I/O) when nothing answers
            raise RuntimeError(f"no sensor answers at {self.addr:#04x}: {exc.strerror}") from None

    def read(self, n: int, reg: int | None = None) -> bytes:
        if reg is not None:
            self.write(reg)
        return os.read(self.fd, n)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        os.close(self.fd)


# --- BME280 / BMP280 (Bosch datasheets BST-BME280-DS002 and BST-BMP280-DS001) ---

def calibration(a: bytes, h: bytes | None) -> tuple[tuple, tuple, tuple | None]:
    """Trimming registers 0x88-0xA1 and 0xE1-0xE7 (BME280 only) -> dig_T, dig_P, dig_H."""
    c = struct.unpack("<HhhHhhhhhhhh", a[:24])
    if h is None:
        return c[:3], c[3:], None
    h2, h3, e4, e5, e6, h6 = struct.unpack("<hBbBbb", h)
    return c[:3], c[3:], (a[25], h2, h3, e4 * 16 | e5 & 0x0F, e6 * 16 | e5 >> 4, h6)


def compensate(adc_t: int, adc_p: int, adc_h: int | None, T: tuple, P: tuple,
               H: tuple | None = None) -> tuple[float, float, float | None]:
    """Bosch's floating point compensation (BME280 datasheet 8.1) -> °C, Pa, %RH (None without H)."""
    t1, t2, t3 = T
    v1 = (adc_t / 16384 - t1 / 1024) * t2
    v2 = (adc_t / 131072 - t1 / 8192) ** 2 * t3
    t_fine = int(v1 + v2)
    temp = (v1 + v2) / 5120

    p1, p2, p3, p4, p5, p6, p7, p8, p9 = P
    v1 = t_fine / 2 - 64000
    v2 = v1 * v1 * p6 / 32768 + v1 * p5 * 2
    v2 = v2 / 4 + p4 * 65536
    v1 = (p3 * v1 * v1 / 524288 + p2 * v1) / 524288
    v1 = (1 + v1 / 32768) * p1
    pressure = 0.0
    if v1:  # avoid a division by zero (sensor not ready)
        p = (1048576 - adc_p - v2 / 4096) * 6250 / v1
        pressure = p + (p9 * p * p / 2147483648 + p * p8 / 32768 + p7) / 16

    if H is None or adc_h is None:
        return temp, pressure, None
    h1, h2, h3, h4, h5, h6 = H
    v = t_fine - 76800
    v = (adc_h - (h4 * 64 + h5 / 16384 * v)) * (h2 / 65536 * (1 + h6 / 67108864 * v * (1 + h3 / 67108864 * v)))
    v *= 1 - h1 * v / 524288
    return temp, pressure, min(max(v, 0.0), 100.0)


def read_bme280(bus: int, addr: int) -> tuple[float, float, float | None]:
    with I2C(bus, addr) as dev:
        chip = dev.read(1, 0xD0)[0]
        if chip not in CHIPS:
            raise RuntimeError(f"no BME280/BMP280 at {addr:#04x} (chip id {chip:#04x})")
        bme = chip == 0x60
        a = dev.read(26, 0x88)
        h = dev.read(7, 0xE1) if bme else None
        if bme:
            dev.write(0xF2, 0x01)  # humidity x1; only takes effect with the next ctrl_meas write
        # temperature and pressure x1, forced mode: Bosch's weather setting, least self-heating
        dev.write(0xF4, 0x25)
        time.sleep(0.02)  # a measurement takes at most 9.3 ms at x1
        raw = dev.read(8 if bme else 6, 0xF7)
    T, P, H = calibration(a, h)
    return compensate(raw[3] << 12 | raw[4] << 4 | raw[5] >> 4, raw[0] << 12 | raw[1] << 4 | raw[2] >> 4,
                      raw[6] << 8 | raw[7] if bme else None, T, P, H)


def climate(temp: float, pa: float, rh: float | None, temp_offset: float = 0, altitude: float = 0) -> dict[str, Any]:
    """Compensated values -> data keys; the offset corrects self-heating, altitude gives sea-level pressure."""
    out = {"temp": round(temp + temp_offset, 1),
           "pressure": round(pa / 100 / (1 - altitude / 44330) ** 5.255, 1)}  # international barometric formula
    if rh is not None:
        def sat(t: float) -> float:  # saturation vapour pressure (Magnus) up to a constant factor
            return math.exp(17.62 * t / (243.12 + t))
        # the same amount of water at the corrected temperature
        out["humidity"] = round(min(rh * sat(temp) / sat(temp + temp_offset), 100.0), 1)
    return out


# --- BH1750 ---

def lux(raw: bytes) -> float:
    return int.from_bytes(raw[:2], "big") / 1.2  # datasheet: count / 1.2 at the default MTreg of 69


def read_bh1750(bus: int, addr: int) -> float:
    with I2C(bus, addr) as dev:
        dev.write(0x01)  # power on
        dev.write(0x20)  # one-time high resolution (1 lx), powers down afterwards
        time.sleep(0.18)  # maximum measurement time
        return lux(dev.read(2))


def brightness_for(current: int, lx: float, lux_min: float, lux_max: float, b_min: int, b_max: int) -> int | None:
    """New brightness for a light level, None to keep the current one. Logarithmic, as the eye sees."""
    if current == 0:
        return None  # display off (by hand, schedule or motion): not ours to turn on
    f = math.log(max(lx, lux_min) / lux_min) / math.log(lux_max / lux_min)
    target = round(b_min + min(f, 1.0) * (b_max - b_min))
    if target != current and (abs(target - current) >= STEP or target in (b_min, b_max)):
        return target
    return None


# --- PIR motion ---

class Presence:
    """Display off after `timeout` seconds without motion, back on at the next motion. A display
    someone else turned off (web UI, schedule) stays off."""

    def __init__(self, api: Any, timeout: float):
        self.api, self.timeout = api, timeout
        self.motion, self.last_motion = False, ""
        self._since = 0.0  # time of the last motion or of the last switch-on
        self._saved: int | None = None  # brightness before we turned the display off
        self._target = 0  # what the schedule asked for at that moment
        self._on = False

    def step(self, motion: bool, now: float) -> None:
        on = self.api.brightness > 0
        if on and not self._on:  # on at the start or switched on elsewhere: restart the countdown
            self._since, self._saved = now, None
        self.motion = motion
        if motion:
            self._since, self.last_motion = now, time.strftime("%H:%M")
            self.release()
        elif on and now - self._since >= self.timeout:
            self._saved, self._target = self.api.brightness, self.api.scheduled_brightness
            self.api.set_brightness(0)
        self._on = self.api.brightness > 0

    def release(self) -> None:
        """Back to the brightness from before, if we turned the display off; if the schedule moved
        on meanwhile (e.g. night off), to what it asks for now."""
        if self._saved is not None:
            target = self.api.scheduled_brightness
            self.api.set_brightness(self._saved if target == self._target else target)
            self._saved = None


def open_pin(pin: int) -> tuple[Any, Any]:
    """GPIO input with pull-down -> (read() -> bool, close())."""
    try:
        import gpiod
        from gpiod.line import Bias, Direction, Value

        req = gpiod.request_lines("/dev/gpiochip0", consumer="dotstage-motion", config={
            pin: gpiod.LineSettings(direction=Direction.INPUT, bias=Bias.PULL_DOWN)})
        return (lambda: req.get_value(pin) == Value.ACTIVE), req.release
    except (ImportError, AttributeError):  # missing, or the old v1 bindings
        pass
    try:
        import lgpio
    except ImportError:
        raise RuntimeError("no GPIO library: sudo apt install python3-libgpiod (v2) or python3-lgpio") from None
    handle = lgpio.gpiochip_open(0)
    lgpio.gpio_claim_input(handle, pin, lgpio.SET_PULL_DOWN)
    return (lambda: lgpio.gpio_read(handle, pin) == 1), (lambda: lgpio.gpiochip_close(handle))


def setup(api) -> None:
    @api.register_service("bme280")
    class BME280(api.Service):
        """Indoor climate from a BME280 (BMP280: no humidity) on I²C: temp, humidity, pressure."""

        help: ClassVar = {
            "en": 'Reads a Bosch **BME280** (or **BMP280**, without humidity) on the I²C pins of the Pi '
              '(SDA = GPIO 2, SCL = GPIO 3, 3.3 V). Turn I²C on first: `sudo raspi-config` → Interface '
              'Options → I2C.\n\nThe sensor measures once per interval and sleeps in between, so it '
              'hardly warms itself. Next to the matrix or the Pi it still reads warm: compare it with a '
              'thermometer and enter the difference as **temperature offset** (humidity is corrected '
              'along). With your **altitude** the pressure is shown at sea level, as weather '
              'services do.\n\nValues: `{bme280.temp}` (°C), `{bme280.humidity}` (%), '
              '`{bme280.pressure}` (hPa). Template: **Indoor climate** (service ID `bme280`).',
            "de": 'Liest einen Bosch **BME280** (oder **BMP280**, ohne Luftfeuchte) an den I²C-Pins des Pi '
              '(SDA = GPIO 2, SCL = GPIO 3, 3,3 V). Schalte I²C zuerst ein: `sudo raspi-config` → '
              'Interface Options → I2C.\n\nDer Sensor misst einmal pro Intervall und schläft dazwischen, '
              'erwärmt sich also kaum selbst. Neben der Matrix oder dem Pi misst er trotzdem zu warm: '
              'vergleiche mit einem Thermometer und trag die Differenz als **Temperatur-Korrektur** ein '
              '(die Luftfeuchte wird mitkorrigiert). Mit deiner **Höhe** wird der Luftdruck auf '
              'Meereshöhe umgerechnet, wie bei Wetterdiensten.\n\nWerte: `{bme280.temp}` (°C), '
              '`{bme280.humidity}` (%), `{bme280.pressure}` (hPa). Vorlage: **Raumklima** '
              '(Dienst-ID `bme280`).',
        }

        i2c_bus: int = Field(1, ge=0)
        i2c_address: Literal["0x76", "0x77"] = "0x76"
        temp_offset: float = Field(0, ge=-10, le=10, description="°C added to the measured temperature")
        altitude: float = Field(0, ge=-500, description="meters above sea level; 0 = pressure as measured")
        interval: float = Field(60, ge=5)

        async def fetch(self) -> dict[str, Any]:
            values = await asyncio.to_thread(read_bme280, self.i2c_bus, int(self.i2c_address, 16))
            return climate(*values, self.temp_offset, self.altitude)

    @api.register_service("light_sensor")
    class LightSensor(api.Service):
        """Ambient light in lux from a BH1750 on I²C; optionally sets the brightness."""

        help: ClassVar = {
            "en": 'Reads a **BH1750** light sensor on the I²C pins of the Pi (SDA = GPIO 2, SCL = GPIO 3, '
              '3.3 V; I²C turned on with `sudo raspi-config`). Address 0x23, or 0x5C with ADDR on 3.3 V.'
              '\n\nWith **auto brightness** the matrix gets brighter with the room: at or below '
              '**lux min** it uses the lowest brightness, at **lux max** the highest, in between on a '
              'logarithmic scale like the eye. It never switches the display off and leaves a display '
              'alone that is off. The brightness is not saved; the next change of the brightness '
              'schedule overrides it until the following reading.\n\nValue: `{light_sensor.lux}`.',
            "de": 'Liest einen **BH1750**-Lichtsensor an den I²C-Pins des Pi (SDA = GPIO 2, SCL = GPIO 3, '
              '3,3 V; I²C mit `sudo raspi-config` einschalten). Adresse 0x23, oder 0x5C mit ADDR an '
              '3,3 V.\n\nMit **automatischer Helligkeit** wird die Matrix mit dem Raum heller: bei oder '
              'unter **Lux min** mit der kleinsten Helligkeit, bei **Lux max** mit der größten, dazwischen '
              'logarithmisch wie das Auge. Sie schaltet die Anzeige nie aus und lässt eine ausgeschaltete '
              'Anzeige in Ruhe. Die Helligkeit wird nicht gespeichert; die nächste Änderung im '
              'Helligkeitsplan überschreibt sie bis zur nächsten Messung.\n\nWert: `{light_sensor.lux}`.',
        }

        i2c_bus: int = Field(1, ge=0)
        i2c_address: Literal["0x23", "0x5C"] = "0x23"
        auto_brightness: bool = False
        lux_min: float = Field(1, gt=0)
        lux_max: float = Field(400, gt=0)
        brightness_min: int = Field(10, ge=1, le=100)
        brightness_max: int = Field(100, ge=1, le=100)
        interval: float = Field(10, ge=1)

        @model_validator(mode="after")
        def _ranges(self):
            if self.lux_max <= self.lux_min or self.brightness_max < self.brightness_min:
                raise ValueError("lux max must be above lux min, brightness max at least brightness min")
            return self

        async def fetch(self) -> dict[str, Any]:
            lx = await asyncio.to_thread(read_bh1750, self.i2c_bus, int(self.i2c_address, 16))
            if self.auto_brightness and (new := brightness_for(
                    api.brightness, lx, self.lux_min, self.lux_max, self.brightness_min, self.brightness_max)):
                api.set_brightness(new)
            return {"lux": round(lx, 1)}

    def watch(svc: Any, presence: Presence, read: Any, close: Any) -> None:
        # a thread, not fetch(): services pause while the display is off; PIR modules hold their
        # output high for seconds after a detection, so polling twice a second misses nothing
        try:
            while api.has_service(svc):  # replaced, disabled or deleted: stop
                presence.step(read(), time.monotonic())
                time.sleep(POLL)
        finally:
            close()
            presence.release()  # never leave the display off behind

    @api.register_service("motion")
    class Motion(api.Service):
        """PIR motion sensor on a GPIO pin: display off without motion. motion, last_motion."""

        help: ClassVar = {
            "en": 'A **PIR motion sensor** (e.g. HC-SR501, AM312) on a GPIO pin: after **off after** '
              'minutes without motion the display turns off, at the next motion it comes back with the '
              'brightness from before. A display you turned off yourself stays off.\n\nConnect VCC '
              '(HC-SR501: 5 V, AM312: 3.3 V), GND and OUT to a free pin; the matrix uses most of them. '
              'With one chain, GPIO 19 is free with the Adafruit HAT/bonnet and with simple adapters. '
              'Needs `python3-libgpiod` (v2) or `python3-lgpio`.\n\nValues: `{motion.motion}` '
              '(true while the sensor sees motion) and `{motion.last_motion}` (time).',
            "de": 'Ein **PIR-Bewegungsmelder** (z. B. HC-SR501, AM312) an einem GPIO-Pin: nach **Aus nach** '
              'Minuten ohne Bewegung geht die Anzeige aus, bei der nächsten Bewegung kommt sie mit der '
              'Helligkeit von vorher zurück. Hast du die Anzeige selbst ausgeschaltet, bleibt sie aus.'
              '\n\nVCC (HC-SR501: 5 V, AM312: 3,3 V), GND und OUT an einen freien Pin anschließen; die '
              'Matrix belegt die meisten. Mit einer Kette ist GPIO 19 beim Adafruit-HAT/-Bonnet und bei '
              'einfachen Adaptern frei. Braucht `python3-libgpiod` (v2) oder `python3-lgpio`.\n\nWerte: '
              '`{motion.motion}` (true, solange der Sensor Bewegung sieht) und `{motion.last_motion}` '
              '(Uhrzeit).',
        }

        gpio_pin: int = Field(19, ge=2, le=27, description="BCM number")
        off_after: float = Field(10, ge=1, description="minutes without motion until the display turns off")
        interval: float = Field(5, ge=1)

        _presence: Presence | None = PrivateAttr(None)
        _thread: threading.Thread | None = PrivateAttr(None)

        async def fetch(self) -> dict[str, Any]:
            if self._thread is None or not self._thread.is_alive():
                if (old := _pins.get(self.gpio_pin)) and old.is_alive():
                    await asyncio.to_thread(old.join, 2 * POLL)  # an edited service: let the old one free the pin
                read, close = open_pin(self.gpio_pin)
                self._presence = Presence(api, self.off_after * 60)
                self._thread = _pins[self.gpio_pin] = threading.Thread(
                    target=watch, args=(self, self._presence, read, close), name=f"motion-{self.id}", daemon=True)
                self._thread.start()
            return {"motion": self._presence.motion, "last_motion": self._presence.last_motion}
