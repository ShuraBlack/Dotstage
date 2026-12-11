"""Raspberry Pi Imager 2 only offers its OS customisation (user, Wi-Fi, SSH) for images listed in a
manifest that names their init format; "Use custom" images get none. This writes that manifest for
a Dotstage image, taking init format and devices from the Raspberry Pi OS Lite (64-bit) entry of the
official list, the one the image is built on.

    python3 scripts/imager_manifest.py base OS_LIST                    -> URL of that Lite image
    python3 scripts/imager_manifest.py check-base OS_LIST FILE         -> fails unless FILE is that image
    python3 scripts/imager_manifest.py manifest OS_LIST VERSION IMG IMG_XZ URL > dotstage.rpi-imager-manifest

OS_LIST: https://downloads.raspberrypi.com/os_list_imagingutility_v4.json, downloaded.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import lzma
import sys
from pathlib import Path

BASE = "Raspberry Pi OS Lite (64-bit)"
ICON = "https://raw.githubusercontent.com/ShuraBlack/Dotstage/main/docs/brand/dotstage-icon.png"


def base_entry(os_list: dict) -> dict:
    def walk(items):
        for item in items:
            yield from walk(item.get("subitems", []))
            yield item
    found = next((o for o in walk(os_list["os_list"]) if o.get("name") == BASE and o.get("url")), None)
    if found is None:
        raise SystemExit(f"{BASE!r} is not in the OS list")
    return found


def sha256(path: Path, unpack: bool = False) -> str:
    h = hashlib.sha256()
    with lzma.open(path) if unpack else path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def check_base(os_list: dict, path: Path) -> None:
    """The downloaded base image against the list: the .xz's hash, or (the list doesn't always carry
    that one) the hash of the unpacked image."""
    base = base_entry(os_list)
    want = base.get("image_download_sha256")
    got = sha256(path) if want else sha256(path, unpack=True)
    want = want or base["extract_sha256"]
    if got != want:
        raise SystemExit(f"{path}: SHA-256 {got} is not {want} from the OS list")


def manifest(os_list: dict, version: str, img: Path, img_xz: Path, url: str) -> dict:
    base = base_entry(os_list)
    tags = set(base["devices"])
    return {
        "imager": {"devices": [d for d in os_list["imager"]["devices"] if tags & set(d.get("tags", []))]},
        "os_list": [{
            "name": f"Dotstage {version}",
            "description": f"LED matrix display on {BASE}; installs itself on the first boot (needs internet)",
            "icon": ICON,
            "website": "https://github.com/ShuraBlack/Dotstage",
            "url": url,
            "extract_size": img.stat().st_size,
            "extract_sha256": sha256(img),
            "image_download_size": img_xz.stat().st_size,
            "image_download_sha256": sha256(img_xz),
            "release_date": dt.date.today().isoformat(),
            "init_format": base["init_format"],  # what the base image understands: cloud-init on Trixie
            "devices": base["devices"],
            "capabilities": base.get("capabilities", []),
        }],
    }


def main(argv: list[str]) -> None:
    os_list = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    if argv[0] == "base" and len(argv) == 2:
        print(base_entry(os_list)["url"])
    elif argv[0] == "check-base" and len(argv) == 3:
        check_base(os_list, Path(argv[2]))
    elif argv[0] == "manifest" and len(argv) == 6:
        print(json.dumps(manifest(os_list, argv[2], Path(argv[3]), Path(argv[4]), argv[5]), indent=2))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
