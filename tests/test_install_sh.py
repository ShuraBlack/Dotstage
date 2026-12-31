"""Runs single functions of scripts/install.sh with the system commands replaced."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "install.sh"
pytestmark = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="needs bash and symlinks")


def bash(tmp_path, functions: list[str], script: str) -> subprocess.CompletedProcess:
    wanted = "; ".join(f"/^{name}() {{.*}}$/p; /^{name}() {{[^}}]*$/,/^}}/p" for name in functions)
    return subprocess.run(["bash", "-c", f"""
        set -euo pipefail
        PREFIX={tmp_path}/opt STATE={tmp_path}/opt/install.state DATA={tmp_path}/data
        log() {{ :; }}; warn() {{ :; }}; die() {{ echo "$*" >&2; exit 1; }}
        eval "$(sed -n '{wanted}' {SCRIPT})"
        {script}
    """], check=False, capture_output=True, text=True)


@pytest.mark.parametrize("pip_works", [False, True])
def test_reinstalling_the_running_version(tmp_path, pip_works):
    release = tmp_path / "opt" / "releases" / "1.0"
    release.mkdir(parents=True)
    (release / "marker").write_text("running")
    (tmp_path / "opt" / "current").symlink_to(release)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "pyproject.toml").write_text("new")
    run = bash(tmp_path, ["state_set", "state_get", "install_release"], f"""
        SRC_DIR={tmp_path}/src WORK={tmp_path}/work VERSION=1.0
        python3() {{ :; }}; pip_retry() {{ {"true" if pip_works else "false"}; }}
        install_release
    """)
    assert (run.returncode == 0) == pip_works, run.stderr
    assert (release / "marker").exists() != pip_works  # put back after a failure, replaced otherwise
    assert (release / "src" / "pyproject.toml").exists() == pip_works
    assert not release.with_name("1.0.old").exists()


@pytest.mark.parametrize(("line", "password"), [
    ("my pass123", "my pass123"), ("pa$word$$99", "pa$word$$99"), ("it's`x`\\\\n", "it's`x`\\\\n"), ("abc#def", "abc#def"),
    ('"quoted # one"  # comment', "quoted # one"), ("'single'", "single"), ("plain   # comment", "plain"),
    ("windows\r", "windows"), ("", ""), ("# only a comment", "# only a comment"),
])
def test_presets_are_read_as_they_are(tmp_path, line, password):
    conf = tmp_path / "dotstage.conf"
    conf.write_bytes(f"# DOTSTAGE_ROWS=1\nDOTSTAGE_ROWS=64   # rows\nPATH=/evil\nDOTSTAGE_PASSWORD={line}".encode())
    run = bash(tmp_path, ["read_conf"], f"""
        read_conf {conf}
        [[ $PATH != /evil ]]
        printf '%s|%s' "$DOTSTAGE_ROWS" "$DOTSTAGE_PASSWORD"
    """)
    assert run.stdout == f"64|{password}", run.stderr


def test_the_sd_card_image_knows_its_version(tmp_path):
    (tmp_path / "src" / "dotstage").mkdir(parents=True)
    (tmp_path / "src" / "dotstage" / "__init__.py").write_text('"""x"""\n\n__version__ = "1.2.3-rc.1"\n')
    (tmp_path / "pyproject.toml").touch()
    script = f"SOURCE=local SCRIPT_DIR={tmp_path}/scripts; mkdir -p $SCRIPT_DIR; fetch_release; echo $VERSION"
    assert bash(tmp_path, ["fetch_release"], script).stdout.strip() == "1.2.3-rc.1"
    (tmp_path / ".git").mkdir()
    assert bash(tmp_path, ["fetch_release"], script).stdout.startswith("local-")


def test_os_options_are_remembered(tmp_path):
    functions = ["state_set", "state_get", "preset"]
    assert bash(tmp_path, functions, "preset wifi on; preset firewall off").stdout.split() == ["on", "off"]
    assert bash(tmp_path, functions, """
        state_set os_options "onewire firewall "
        preset wifi on; preset firewall off; preset onewire on
    """).stdout.split() == ["off", "on", "on"]


@pytest.mark.parametrize(("saved", "preset", "mode"), [
    ("install", "", "install"), ("off", "", "off"), ("install", "off", "off"), (None, "", "check"),
])
def test_installing_again_keeps_the_update_mode(tmp_path, saved, preset, mode):
    if saved:
        (tmp_path / "settings.json").write_text(f'{{\n  "auto_update": "{saved}",\n  "fps": 60\n}}')
    run = bash(tmp_path, ["install_service", "ask_input"], f"""
        DATA={tmp_path} DOTSTAGE_REPO=r SVC_USER=u REBOOT=1 DOTSTAGE_AUTO_UPDATE={preset}
        interactive() {{ return 1; }}
        ask_yesno() {{ :; }}
        state_set() {{ :; }}
        install_units() {{ :; }}
        chown() {{ :; }}
        dotstage_cli() {{ echo "$@" >&2; }}
        install_service
    """)
    assert run.stderr.strip() == f"config auto_update={mode}"
