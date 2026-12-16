"""Local runtime readiness; only the explicit install action may download."""
import json
import os
from pathlib import Path
import shutil
import stat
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


def trusted_path(path):
    """Reject links and replaceable components, allowing sticky /tmp parents."""
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if info.st_uid not in (0, os.getuid()) or stat.S_ISLNK(info.st_mode):
            return False
        if info.st_mode & 0o022 and not (
            part != path and info.st_uid == 0 and info.st_mode & stat.S_ISVTX
        ):
            return False
    return True


def private_dir(path):
    info = path.lstat()
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and not info.st_mode & 0o077 and trusted_path(path))


def checked_runtime(data, target):
    # Accept only a real venv or the relative link published by setup().
    if target.is_symlink():
        link = target.readlink()
        if (target.lstat().st_uid != os.getuid() or len(link.parts) != 2
                or not link.parts[0].startswith("runtime-") or link.name != "env"
                or not private_dir(data / link.parent)):
            return None
        target = data / link
    if not private_dir(target) or not trusted_path(target / "bin"):
        return None
    python = target / "bin/python"
    if python.lstat().st_uid != os.getuid():
        return None
    # uv normally links directly to system Python or its managed distribution.
    if python.is_symlink():
        dest = python.readlink()
        python = dest if dest.is_absolute() else python.parent / dest
    if not trusted_path(python) or not python.is_file():
        return None
    resolved = python.resolve(strict=True)
    if not (resolved == Path(sys.executable).resolve() or
            (resolved.is_relative_to(Path.home() / ".local/share/uv/python")
             and resolved.parent.name == "bin" and resolved.name.startswith("python"))):
        return None
    return target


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
    if not data.is_absolute():
        return "incompatible"
    if os.path.lexists(data) and not private_dir(data):
        return "incompatible"
    target = data / "venv"
    if os.path.lexists(target):
        try:
            target = checked_runtime(data, target)
        except (OSError, RuntimeError):
            return "incompatible"
        return "ready" if target and works(target) else "incompatible"
    uv = shutil.which("uv")
    if not uv:
        return "missing"
    if not install:
        return "available"

    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not private_dir(data):
        return "incompatible"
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
        if not checked_runtime(data, runtime):
            return "failed"
        run("pip", "install", "--python", str(runtime / "bin/python"),
            "--require-hashes", "--only-binary", ":all:", "-r", str(LOCK))
        if not checked_runtime(data, runtime) or not works(runtime):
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
