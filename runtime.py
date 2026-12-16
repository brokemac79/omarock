"""Local runtime readiness; only the explicit install action may download."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

LOCK = Path(__file__).resolve().with_name("runtime.lock")
PROBE = """
from importlib.metadata import version
import sys
if sys.version_info < (3, 12) or version('python-roborock') != '7.23.2':
    sys.exit(1)
from roborock.data import UserData
from roborock.devices.cache import CacheData
from roborock.devices.device_manager import UserParams, create_device_manager
from roborock.web_api import RoborockApiClient
from roborock.map.map_parser import MapParser, MapParserConfig
"""


def works(folder):
    try:
        return subprocess.run(
            [str(folder / "bin/python"), "-I", "-B", "-c", PROBE],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=15
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def setup(data, install=False):
    target = data / "venv"
    if os.path.lexists(target):
        return "ready" if works(target) else "incompatible"
    uv = shutil.which("uv")
    if not uv:
        return "missing"
    if not install:
        return "available"

    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    build = Path(tempfile.mkdtemp(prefix="runtime-", dir=data))
    env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG") if k in os.environ}

    def run(*args):
        subprocess.run([uv, "--no-config", "--no-progress", *args],
                       env=env, cwd=build, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=True, timeout=240)

    try:
        run("venv", "--python", "3.12", str(build / "env"))
        runtime = build / "env"
        run("pip", "install", "--python", str(runtime / "bin/python"),
            "--require-hashes", "--only-binary", ":all:", "-r", str(LOCK))
        if not works(runtime):
            return "failed"
        # Publish only a healthy runtime. Never replace a concurrent installation.
        target.symlink_to(Path(build.name) / runtime.name, target_is_directory=True)
        build = None
        return "ready"
    finally:
        if build is not None:
            shutil.rmtree(build, ignore_errors=True)


if __name__ == "__main__":
    os.umask(0o077)
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    try:
        state = setup(home / "omarock", sys.argv[1:] == ["install"])
    except (OSError, subprocess.SubprocessError):
        state = "failed"
    print(json.dumps({"state": state}))
