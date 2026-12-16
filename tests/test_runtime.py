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
        target.mkdir(parents=True)
        marker = target / "marker"
        marker.touch()
        for valid, state in [(True, "ready"), (False, "incompatible")]:
            works.return_value = valid
            self.assertEqual(runtime.setup(self.data, True), state)
            self.assertTrue(marker.exists())

    @patch("runtime.shutil.which", return_value="/usr/bin/uv")
    @patch("runtime.subprocess.run")
    @patch("runtime.works", return_value=False)
    def test_failed_probe(self, works, run, which):
        self.assertEqual(runtime.setup(self.data, True), "failed")
        self.assertEqual(list(self.data.iterdir()), [])
        command = run.call_args.args[0]
        self.assertIn("--require-hashes", command)
        self.assertIn("--only-binary", command)
