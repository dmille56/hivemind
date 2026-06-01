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
                self.assertEqual(config.pi_config_dir, Path.home() / ".pi" / "agent")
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
                        'music_enabled = false',
                        'music_volume = 73',
                        'music_path = "assets/audio/music.mp3"',
                        '',
                        '[profiles.default]',
                        'permission_request_sound = "assets/audio/permission_request.wav"',
                        'sounds_volume = 88',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            config = load_config(config_path)

            self.assertEqual(config.milli_binary, "tools/milli")
            self.assertFalse(config.music_enabled)
            self.assertEqual(config.music_volume, 73)
            self.assertEqual(config.music_path, (root / "assets" / "audio" / "music.mp3").resolve())
            self.assertEqual(
                config.profile().permission_request_sound,
                (root / "assets" / "audio" / "permission_request.wav").resolve(),
            )
            self.assertEqual(config.profile().sounds_volume, 88)


if __name__ == "__main__":
    unittest.main()
