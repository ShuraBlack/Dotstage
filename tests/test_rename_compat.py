"""What installs and mods from before the rename to Dotstage still rely on."""

import subprocess
import sys

import dotstage.nodes.primitives
from dotstage.assets import AssetManager
from dotstage.boot import BUILTIN, find
from dotstage.mods import ModInfo


def test_old_import_name_is_the_same_module():
    import pyxel.nodes.primitives  # mods written for Pyxel

    assert pyxel.nodes.primitives is dotstage.nodes.primitives
    assert pyxel.__version__ == dotstage.__version__


def test_old_cli_still_runs():
    # systemd units of existing installs run `python -m pyxel ...`
    out = subprocess.run([sys.executable, "-m", "pyxel", "--version"], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == dotstage.__version__


def test_old_names_in_settings_and_mods(tmp_path):
    assert find("pyxel", tmp_path) == find("dotstage", tmp_path) == BUILTIN  # boot_animation saved as "pyxel"
    assert AssetManager(tmp_path)._find("images", "pyxel-boot") == BUILTIN  # gif elements naming the old asset
    assert ModInfo.model_validate({"name": "m", "min_pyxel": "9.0"}).min_dotstage == "9.0"
