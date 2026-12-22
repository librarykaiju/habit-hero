"""The logo has one source (static/logo.js); the favicon and phone icon are built from it."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_logo  # noqa: E402


class TestLogo(unittest.TestCase):
    def test_generated_files_match_logo_js(self):
        for path, data in build_logo.outputs().items():
            with self.subTest(file=path.name):
                self.assertTrue(path.exists(), f"{path.name} missing: run python tools/build_logo.py")
                self.assertEqual(path.read_bytes(), data, f"{path.name} is out of date: run python tools/build_logo.py")

    def test_logo_grid_is_square_and_fully_coloured(self):
        rows, palette = build_logo.read_logo()
        self.assertEqual(len(rows), len(rows[0]))
        self.assertTrue(set("".join(rows)) <= set(palette), "every letter in the grid needs a palette colour")

    def test_touch_icon_is_180px_png(self):
        data = build_logo.outputs()[build_logo.STATIC / "apple-touch-icon.png"]
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(int.from_bytes(data[16:20], "big"), 180)
        self.assertEqual(int.from_bytes(data[20:24], "big"), 180)


if __name__ == "__main__":
    unittest.main()
