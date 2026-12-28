"""Runs single functions of scripts/install.sh with the system commands replaced."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "install.sh"


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="needs bash and symlinks")
@pytest.mark.parametrize("pip_works", [False, True])
def test_reinstalling_the_running_version(tmp_path, pip_works):
    release = tmp_path / "opt" / "releases" / "1.0"
    release.mkdir(parents=True)
    (release / "marker").write_text("running")
    (tmp_path / "opt" / "current").symlink_to(release)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "pyproject.toml").write_text("new")
    run = subprocess.run(["bash", "-c", f"""
        set -euo pipefail
        PREFIX={tmp_path}/opt SRC_DIR={tmp_path}/src WORK={tmp_path}/work VERSION=1.0 STATE={tmp_path}/opt/install.state
        log() {{ :; }}; warn() {{ :; }}; python3() {{ :; }}
        pip_retry() {{ {"true" if pip_works else "false"}; }}
        eval "$(sed -n '/^state_[sg]et()/p; /^install_release() {{/,/^}}/p' {SCRIPT})"
        install_release
    """], check=False, capture_output=True, text=True)
    assert (run.returncode == 0) == pip_works, run.stderr
    assert (release / "marker").exists() != pip_works  # put back after a failure, replaced otherwise
    assert (release / "src" / "pyproject.toml").exists() == pip_works
    assert not release.with_name("1.0.old").exists()
