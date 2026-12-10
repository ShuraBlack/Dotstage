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


def test_base_sha256_checks_the_download(tmp_path, capsys):
    os_list = json.loads(json.dumps(OS_LIST))
    os_list["os_list"][0]["subitems"][1]["image_download_sha256"] = "ab" * 32
    (tmp_path / "os_list.json").write_text(json.dumps(os_list))
    im.main(["base-sha256", str(tmp_path / "os_list.json")])
    assert capsys.readouterr().out.strip() == "ab" * 32
