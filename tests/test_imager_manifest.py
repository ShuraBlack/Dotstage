import hashlib
import importlib.util
import json
import lzma
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("imager_manifest", Path(__file__).parent.parent / "scripts" / "imager_manifest.py")
im = importlib.util.module_from_spec(spec)
spec.loader.exec_module(im)

OS_LIST = {
    "imager": {"devices": [{"name": "Raspberry Pi 5", "tags": ["pi5-64bit"]}, {"name": "Pi 1", "tags": ["pi1-32bit"]}]},
    "os_list": [{"name": "Raspberry Pi OS (other)", "subitems": [
        {"name": "Raspberry Pi OS Lite (32-bit)", "url": "https://x/armhf.img.xz", "devices": ["pi1-32bit"]},
        {"name": "Raspberry Pi OS Lite (64-bit)", "url": "https://x/arm64.img.xz", "init_format": "cloudinit-rpi",
         "devices": ["pi5-64bit"], "capabilities": ["rpi_connect"]},
    ]}],
}


def test_manifest_takes_init_format_and_devices_from_the_base(tmp_path):
    assert im.base_entry(OS_LIST)["url"] == "https://x/arm64.img.xz"
    img, xz = tmp_path / "d.img", tmp_path / "d.img.xz"
    img.write_bytes(b"\0" * 4096)
    xz.write_bytes(lzma.compress(img.read_bytes()))
    m = im.manifest(OS_LIST, "1.2.3", img, xz, "https://y/d.img.xz")
    assert [d["name"] for d in m["imager"]["devices"]] == ["Raspberry Pi 5"]
    (entry,) = m["os_list"]
    assert (entry["name"], entry["url"], entry["init_format"], entry["devices"]) == (
        "Dotstage 1.2.3", "https://y/d.img.xz", "cloudinit-rpi", ["pi5-64bit"])
    assert entry["extract_size"] == 4096 and entry["image_download_size"] == xz.stat().st_size
    assert entry["extract_sha256"] == hashlib.sha256(b"\0" * 4096).hexdigest()


def test_missing_base_fails():
    with pytest.raises(SystemExit):
        im.base_entry({"imager": {}, "os_list": []})


def test_the_base_download_is_checked(tmp_path):
    xz = tmp_path / "base.img.xz"
    xz.write_bytes(lzma.compress(b"image"))
    base = json.loads(json.dumps(OS_LIST))
    entry = base["os_list"][0]["subitems"][1]
    entry["extract_sha256"] = hashlib.sha256(b"image").hexdigest()  # since 2026-12 often the only one
    (tmp_path / "os_list.json").write_text(json.dumps(base))
    im.main(["check-base", str(tmp_path / "os_list.json"), str(xz)])
    entry["image_download_sha256"] = hashlib.sha256(xz.read_bytes()).hexdigest()  # preferred when listed
    im.check_base(base, xz)
    xz.write_bytes(lzma.compress(b"other"))
    for listed in (entry, {k: v for k, v in entry.items() if k != "image_download_sha256"}):
        base["os_list"][0]["subitems"][1] = listed
        with pytest.raises(SystemExit):
            im.check_base(base, xz)
