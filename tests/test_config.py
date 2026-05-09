from pathlib import Path
import tempfile
import unittest

from hivemind.config import load_config


class ConfigTests(unittest.TestCase):
    def test_load_default_profile(self):
        config = load_config(Path("/nonexistent/config.toml"))
        self.assertEqual(config.default_profile, "default")
        self.assertIn("default", config.profiles)


if __name__ == "__main__":
    unittest.main()
