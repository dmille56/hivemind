from pathlib import Path
import tempfile
import unittest
import os

from hivemind.config import load_config


class ConfigTests(unittest.TestCase):
    def test_load_default_profile(self):
        # Ensure defaults are tested even if a hivemind.toml exists in the
        # repo working directory.
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                config = load_config(Path("/nonexistent/config.toml"))
                self.assertEqual(config.default_profile, "default")
                self.assertIn("default", config.profiles)
                self.assertEqual(config.sidebar_theme, "default")
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
