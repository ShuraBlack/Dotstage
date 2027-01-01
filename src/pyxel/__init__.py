"""Old name of Dotstage. `import pyxel.x` returns the module `dotstage.x` itself (not a copy, so
registries and types stay shared): mods written for Pyxel and `python -m pyxel` in the systemd units
of installs from before the rename keep working.

shortcut: compatibility alias, kept in all of 1.x (old mods and updates from before 0.8 need it), remove in 2.0."""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys


class _Alias(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path, target=None):
        if name.startswith("pyxel.") and name != "pyxel.__main__":
            return importlib.util.spec_from_loader(name, self)
        return None

    def create_module(self, spec):
        return importlib.import_module("dotstage" + spec.name.removeprefix("pyxel"))

    def exec_module(self, module):
        pass  # already executed as dotstage.*


if not any(isinstance(f, _Alias) for f in sys.meta_path):
    sys.meta_path.insert(0, _Alias())

from dotstage import __version__  # noqa: F401
