"""Exercise the offline consumer without credentials or network."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def run_example(*args):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run([sys.executable, str(ROOT / "examples" / "offline_terminal.py"), *args],
                          capture_output=True, text=True, env=env, timeout=15, check=False)


class OfflineTerminalTests(unittest.TestCase):
    def test_preview_confirm_and_replay(self):
        preview = run_example()
        self.assertEqual(preview.returncode, 0, preview.stderr)
        result = json.loads(preview.stdout)
        self.assertEqual(result["mode"], "offline")
        self.assertEqual(result["outcome"], "FULL")
        self.assertEqual(result["filled_lots"], 3)
        self.assertFalse(result["recorded"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "simulation.sqlite"
            wrong = run_example("--journal", str(path), "--confirm-digest", "wrong")
            self.assertNotEqual(wrong.returncode, 0)
            self.assertFalse(path.exists())
            for _ in range(2):
                confirmed = run_example("--journal", str(path), "--confirm-digest", result["digest"])
                self.assertEqual(confirmed.returncode, 0, confirmed.stderr)
                self.assertTrue(json.loads(confirmed.stdout)["recorded"])
            import sqlite3
            with closing(sqlite3.connect(path)) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM simulation_records").fetchone(), (1,))

    def test_confirmation_requires_both_arguments(self):
        self.assertNotEqual(run_example("--confirm-digest", "wrong").returncode, 0)
        self.assertNotEqual(run_example("--journal", "unused.sqlite").returncode, 0)


if __name__ == "__main__":
    unittest.main()
