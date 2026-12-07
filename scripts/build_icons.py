"""Render the Lucide icons (the web UI's icon set) into one alpha atlas for the matrix `icon` node.

Run after updating @lucide/svelte in web/:  python scripts/build_icons.py
Needs Playwright with Edge or Chromium (only on the dev machine; the Pi just reads the PNG).
Writes src/dotstage/assets_builtin/icons/lucide.png (CELL px per icon, row by row), lucide.txt
(names in the same order) and LICENSE.
"""

from __future__ import annotations

import base64
import io
import json
import re
import shutil
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "web/node_modules/@lucide/svelte"
OUT = ROOT / "src/dotstage/assets_builtin/icons"
CELL, COLS = 48, 64  # 48 divides evenly into 8, 12, 16, 24: small sizes stay sharp


def svg(node: list) -> str:
    body = "".join(f"<{tag} " + " ".join(f'{k}="{v}"' for k, v in attrs.items() if k != "key") + "/>"
                   for tag, attrs in node)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{CELL}" height="{CELL}" viewBox="0 0 24 24" '
            'fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            f"{body}</svg>")


def main() -> None:
    icons = {}
    for f in sorted((PKG / "dist/icons").glob("*.svelte")):
        m = re.search(r"__iconData = (\{.*?\});\n", f.read_text(encoding="utf-8"))
        data = json.loads(m.group(1))
        icons[data["name"]] = svg(data["node"])
    names = sorted(icons)
    rows = -(-len(names) // COLS)
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:  # noqa: BLE001 - no Edge: Playwright's own Chromium
            browser = p.chromium.launch()
        page = browser.new_page()
        url = page.evaluate("""async ([svgs, cell, cols, rows]) => {
          const c = new OffscreenCanvas(cols * cell, rows * cell), g = c.getContext('2d')
          await Promise.all(svgs.map(async (s, i) => {
            const img = new Image()
            img.src = 'data:image/svg+xml;base64,' + btoa(s)
            await img.decode()
            g.drawImage(img, (i % cols) * cell, Math.floor(i / cols) * cell, cell, cell)
          }))
          const blob = await c.convertToBlob({ type: 'image/png' })
          const bytes = new Uint8Array(await blob.arrayBuffer())
          let bin = ''; for (const b of bytes) bin += String.fromCharCode(b)
          return btoa(bin)
        }""", [[icons[n] for n in names], CELL, COLS, rows])
        browser.close()
    atlas = Image.open(io.BytesIO(base64.b64decode(url))).getchannel("A")
    OUT.mkdir(parents=True, exist_ok=True)
    atlas.save(OUT / "lucide.png", optimize=True)
    (OUT / "lucide.txt").write_text("\n".join(names) + "\n", encoding="utf-8")
    shutil.copyfile(PKG / "LICENSE", OUT / "LICENSE")
    version = json.loads((PKG / "package.json").read_text(encoding="utf-8"))["version"]
    print(f"{len(names)} icons from Lucide {version}, {(OUT / 'lucide.png').stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
