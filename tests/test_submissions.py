"""tools/submissions.py: checking and adding community design submissions."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import submissions  # noqa: E402


def issue_body(design, artist="Ada", licensed=True, own=True, link="_No response_"):
    tick = lambda on: "X" if on else " "  # noqa: E731
    return f"""### Credit name

{artist}

### Artist link (optional)

{link}

### Design JSON

```json
{json.dumps({"type": "habit-hero-design", "version": 1, "artist": "ignored", "design": design})}
```

### Notes (optional)

_No response_

### License and ownership

- [{tick(licensed)}] I license this design under CC-BY 4.0.
- [{tick(own)}] This is my own work, or I have permission to share it.
"""


LUTE = {"kind": "gear", "name": "Test Lute", "slot": "weapon", "rarity": "rare",
        "color": "#a7b1bb", "accent": "#f9c076", "pixels": [[24, 20, "m"], [25, 21, "a"]]}


class TestSubmissions(unittest.TestCase):
    def test_issue_form_is_parsed_and_issue_fields_win(self):
        design, extra = submissions.parse(issue_body(LUTE, link="https://example.com/ada"))
        self.assertTrue(extra["from_issue"] and extra["licensed"] and extra["own_work"])
        self.assertEqual((design["name"], design["artist"], design["credit_url"]),
                         ("Test Lute", "Ada", "https://example.com/ada"))

    def test_valid_design_passes_and_keeps_only_known_fields(self):
        entry = submissions.check(dict(LUTE, artist="Ada", sneaky="<script>"))
        self.assertNotIn("sneaky", entry)
        self.assertEqual(entry["license"], "CC-BY-4.0")

    def test_remix_credit_is_kept_and_checked(self):
        entry = submissions.check(dict(LUTE, artist="Ada", remix_of="Wizard Hat by Habit Hero"))
        self.assertEqual(entry["remix_of"], "Wizard Hat by Habit Hero")
        self.assertIn("a remix of Wizard Hat by Habit Hero", submissions.describe(entry))
        for bad in ("x" * 121, "two\nlines", 5):
            with self.subTest(bad), self.assertRaises(submissions.Rejected):
                submissions.check(dict(LUTE, artist="Ada", remix_of=bad))

    def test_rejections(self):
        cases = {
            "taken name": dict(LUTE, name="Wizard Hat", artist="Ada"),
            "bad slot": dict(LUTE, slot="cape2", artist="Ada"),
            "no pixels": dict(LUTE, pixels=[], artist="Ada"),
            "no artist": dict(LUTE, artist=""),
            "bad link": dict(LUTE, artist="Ada", credit_url="javascript:alert(1)"),
            "bad kind": dict(LUTE, kind="pet", artist="Ada"),
        }
        for label, design in cases.items():
            with self.subTest(label), self.assertRaises(submissions.Rejected):
                submissions.check(design)

    def test_main_needs_both_license_boxes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "issue.md"
            p.write_text(issue_body(LUTE, own=False), encoding="utf-8")
            self.assertEqual(submissions.main(["check", str(p)]), 1)
            p.write_text(issue_body(LUTE), encoding="utf-8")
            self.assertEqual(submissions.main(["check", str(p)]), 0)

    def test_add_appends_and_starts_new_pack_when_full(self):
        saved = submissions.ART_DIR
        with tempfile.TemporaryDirectory() as d:
            submissions.ART_DIR = Path(d)
            shutil.copy(saved / "README.md", Path(d) / "README.md")
            try:
                first = submissions.add(submissions.clean(dict(LUTE, artist="Ada")))
                self.assertEqual(first.name, "community-01.json")
                pack = json.loads(first.read_text(encoding="utf-8"))
                pack["items"] *= submissions.PACK_SIZE
                first.write_text(json.dumps(pack), encoding="utf-8")
                second = submissions.add(submissions.clean(dict(LUTE, name="Other", artist="Bo")))
                self.assertEqual(second.name, "community-02.json")
                self.assertEqual(json.loads(second.read_text(encoding="utf-8"))["pack"], "Community pack 2")
            finally:
                submissions.ART_DIR = saved


if __name__ == "__main__":
    unittest.main()
