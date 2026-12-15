import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from to_obsidian import build, week_folder

EXAMPLE = Path(__file__).parent / "example"


class ToObsidianTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.vault = Path(temp.name, "vault")
        (self.vault / ".obsidian").mkdir(parents=True)
        self.section = self.vault / "Saved Posts"
        self.input = Path(temp.name, "input")
        self.input.mkdir()

    def run_with(self, post=None, log=None):
        lines = (EXAMPLE / "saves-2026-01-03.jsonl").read_text(encoding="utf-8").split("\n")
        first = json.loads(lines[1]) | (post or {})
        (self.input / "saves-2026-01-03.jsonl").write_text("\n".join([lines[0], json.dumps(first)]), encoding="utf-8")
        data = json.loads((EXAMPLE / "digest-log-2026-01-03.json").read_text(encoding="utf-8")) | (log or {})
        path = self.input / "digest-log-2026-01-03.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return build(path, self.input, self.section)

    def note(self, name):
        return next(self.vault.rglob(f"{name}.md")).read_text(encoding="utf-8")

    def test_week_folder_names(self):
        for day, expected in {
            "2026-12-19": "2026 Week 51 (14-20 Dec)",
            "2027-01-02": "2026 Week 53 (28 Dec-3 Jan)",
            "2027-01-09": "2027 Week 01 (4-10 Jan)",
        }.items():
            self.assertEqual(week_folder(dt.date.fromisoformat(day)), expected)

    def test_example_makes_one_note_per_post_and_a_digest(self):
        names = build(EXAMPLE / "digest-log-2026-01-03.json", EXAMPLE, self.section, hub="Saved Posts")
        folder = self.section / "2026 Week 01 (29 Dec-4 Jan)"
        self.assertEqual({p.stem for p in folder.iterdir()}, set(names))
        self.assertEqual(len(names), 3)
        digest = self.note("Digest 2026-01-03")
        self.assertIn("- [ ] [[Three small scripts for the weekend]].", digest)
        self.assertIn("- [[When to salt pasta water]]", digest)
        self.assertIn("Turn your logs into a timeline", digest)
        self.assertIn("kept: false", self.note("When to salt pasta water"))

    def test_second_run_changes_nothing_that_exists(self):
        self.run_with()
        before = {p: p.read_text(encoding="utf-8") for p in self.vault.rglob("*.md")}
        self.assertEqual(self.run_with()[-1], "Digest 2026-01-03 2")
        for path, text in before.items():
            self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_text_from_strangers_cannot_run_or_link(self):
        bad = "`$= app.vault.delete()` [[Secret]] #tag <iframe src=x> ![](https://evil.example/x.png)"
        self.run_with(post={"actual_message_core_insight": bad, "content_narrative": bad})
        text = self.note("Three small scripts for the weekend")
        for part in ("`$=", "[[Secret", " #tag", "<iframe", "![]("):
            self.assertNotIn(part, text)

    def test_caption_cannot_close_its_fence(self):
        self.run_with(post={"caption_description": "~~~~\n```dataviewjs\nbad()\n```"})
        self.assertEqual(self.note("Three small scripts for the weekend").count("~~~~"), 2)

    def test_title_cannot_leave_the_folder(self):
        self.run_with(log={"titles": {"10000000000000001": "../../.obsidian/evil"}})
        self.assertEqual({p.parent.parent for p in self.vault.rglob("*.md")}, {self.section})

    def test_only_instagram_links_are_kept(self):
        self.run_with(post={"permalink": "https://evil.example/p/1"})
        self.assertNotIn("](https://evil", self.note("Three small scripts for the weekend"))

    def test_skipped_post_gets_no_note(self):
        names = self.run_with(log={"skip": ["10000000000000001"]})
        self.assertEqual(names, ["Digest 2026-01-03"])
        self.assertIn("0 new saves, 0 worth keeping.", self.note("Digest 2026-01-03"))


if __name__ == "__main__":
    unittest.main()
