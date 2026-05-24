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

    def test_load_milli_binary_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "hivemind.toml"
            config_path.write_text(
                '\n'.join(
                    [
                        'milli_binary = "tools/milli"',
                        '',
                        '[profiles.default]',
                        'permission_request_sound = "assets/audio/permission_request.wav"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            config = load_config(config_path)

            self.assertEqual(config.milli_binary, "tools/milli")
            self.assertEqual(
                config.profile().permission_request_sound,
                (root / "assets" / "audio" / "permission_request.wav").resolve(),
            )


if __name__ == "__main__":
    unittest.main()
