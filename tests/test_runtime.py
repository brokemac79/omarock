import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import runtime


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / ".." / Path(temp.name).name / "test data"

    @patch("runtime.subprocess.run")
    @patch("runtime.shutil.which", return_value="/usr/bin/uv")
    def test_check_never_installs(self, which, run):
        self.assertEqual(runtime.setup(self.data), "available")
        self.assertFalse(self.data.exists())
        run.assert_not_called()

    @patch("runtime.shutil.which", return_value=None)
    def test_missing_uv(self, which):
        self.assertEqual(runtime.setup(self.data, True), "missing")
        self.assertFalse(self.data.exists())

    @patch("runtime.shutil.which", return_value="/usr/bin/uv")
    @patch("runtime.subprocess.run", side_effect=subprocess.TimeoutExpired("uv", 240))
    def test_interruption(self, run, which):
        with self.assertRaises(subprocess.TimeoutExpired):
            runtime.setup(self.data, True)
        self.assertEqual(list(self.data.iterdir()), [])

    @patch("runtime.works")
    def test_preserve_existing(self, works):
        target = self.data / "venv"
        self.data.mkdir(mode=0o700)
        target.mkdir(mode=0o700)
        (target / "bin").mkdir(mode=0o700)
        (target / "bin/python").symlink_to(Path(runtime.sys.executable).resolve())
        marker = target / "marker"
        marker.touch()
        for valid, state in [(True, "ready"), (False, "incompatible")]:
            works.return_value = valid
            self.assertEqual(runtime.setup(self.data, True), state)
            self.assertTrue(marker.exists())

    @patch("runtime.shutil.which", return_value="/usr/bin/uv")
    @patch("runtime.subprocess.run")
    @patch("runtime.works", return_value=False)
    @patch("runtime.checked_runtime", return_value=True)
    def test_failed_probe(self, checked, works, run, which):
        self.assertEqual(runtime.setup(self.data, True), "failed")
        self.assertEqual(list(self.data.iterdir()), [])
        command = run.call_args.args[0]
        self.assertIn("--require-hashes", command)
        self.assertIn("--only-binary", command)

    @patch("runtime.subprocess.run")
    def test_unsafe_runtime_never_launches(self, run):
        self.data.mkdir(mode=0o700)
        target = self.data / "venv"
        target.symlink_to(self.data.parent)
        self.assertEqual(runtime.setup(self.data), "incompatible")
        target.unlink()
        build = self.data / "runtime-test"
        build.mkdir(mode=0o700)
        env = build / "env"
        env.mkdir(mode=0o700)
        (env / "bin").mkdir(mode=0o700)
        target.symlink_to("runtime-test/env")
        python = env / "bin/python"
        python.symlink_to("/usr/bin/false")
        self.assertEqual(runtime.setup(self.data), "incompatible")
        python.unlink()
        python.symlink_to(Path(runtime.sys.executable).resolve())
        for folder in (self.data, build, env, env / "bin"):
            folder.chmod(0o777)
            self.assertEqual(runtime.setup(self.data), "incompatible")
            folder.chmod(0o700)
        run.assert_not_called()
        run.return_value.returncode = 0
        self.assertEqual(runtime.setup(self.data), "ready")
