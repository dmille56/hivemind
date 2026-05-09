from pathlib import Path
import tempfile
import unittest

from hivemind.animation import default_animation, load_animation


class AnimationTests(unittest.TestCase):
    def test_invalid_animation_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text('{"frames": [', encoding="utf-8")

            asset = load_animation(path)

            self.assertEqual(asset.width, default_animation().width)
            self.assertEqual(asset.height, default_animation().height)


if __name__ == "__main__":
    unittest.main()
