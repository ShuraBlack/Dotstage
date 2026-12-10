"""Golden images: every scene template is rendered like the docs previews (frozen clock, fixed random
numbers, demo data) and compared pixel by pixel with tests/golden/<template>.png. Any change to how a
template looks fails here; if the change is wanted, write new references and commit them:

    UPDATE_GOLDEN=1 pytest tests/test_golden.py
"""

import importlib.util
import os
import tempfile
from pathlib import Path

import pytest
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden"
UPDATE = os.environ.get("UPDATE_GOLDEN") == "1"

spec = importlib.util.spec_from_file_location("gen_docs", ROOT / "scripts" / "gen_docs.py")
gen_docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen_docs)


@pytest.fixture(scope="module")
def rendered():
    """{file name: frame} of all templates, rendered once for the whole module."""
    with tempfile.TemporaryDirectory() as tmp, gen_docs.frozen_clock():
        app = gen_docs.App(Path(tmp), backend="preview")
        ctx = gen_docs.demo_data(app)
        return {f"{name.replace('/', '_').replace('@', '_')}.png":
                gen_docs.render_template(tpl, ctx, gen_docs.template_size(name)).convert("RGB")
                for name, tpl in sorted(app.templates.items()) if not name.endswith("video")}  # needs a real video


def test_templates_look_like_their_golden_images(rendered):
    if UPDATE:
        GOLDEN.mkdir(exist_ok=True)
        for old in GOLDEN.glob("*.png"):
            old.unlink()
        for file, img in rendered.items():
            img.save(GOLDEN / file, optimize=True)
        pytest.skip(f"wrote {len(rendered)} golden images")
    changed = []
    for file, img in rendered.items():
        ref = GOLDEN / file
        if not ref.exists():
            changed.append(f"{file}: no golden image")
            continue
        old = Image.open(ref).convert("RGB")
        if old.size != img.size:
            changed.append(f"{file}: size {old.size} -> {img.size}")
        elif box := ImageChops.difference(old, img).getbbox():
            changed.append(f"{file}: pixels differ in {box}")
    changed += [f"{p.name}: template gone" for p in GOLDEN.glob("*.png") if p.name not in rendered]
    assert not changed, ("templates render differently than their golden images (if wanted: "
                         "UPDATE_GOLDEN=1 pytest tests/test_golden.py):\n  " + "\n  ".join(changed))
