import unittest

from hivemind.protocol import indicator_for_state, truncate


class ProtocolTests(unittest.TestCase):
    def test_indicator(self):
        self.assertEqual(indicator_for_state("requesting_permissions"), "perm")

    def test_truncate(self):
        self.assertEqual(truncate("abcdef", 4), "abc…")


if __name__ == "__main__":
    unittest.main()
