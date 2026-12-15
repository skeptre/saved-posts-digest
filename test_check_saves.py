import json
import tempfile
import unittest
from pathlib import Path

from check_saves import MAX_BYTES, POST_FIELDS, check_folder

STATUS = {"record": "status", "run_date": "2026-01-03", "posts_in_file": 1,
          "total_saved": 1, "retrievable": 1, "problems": None}
POST = dict.fromkeys(POST_FIELDS) | {"media_id": "1"}


class CheckFolderTest(unittest.TestCase):
    def check(self, files):
        with tempfile.TemporaryDirectory() as folder:
            for name, records in files.items():
                lines = [r if isinstance(r, str) else json.dumps(r) for r in records]
                Path(folder, name).write_text("\n".join(lines), encoding="utf-8")
            return check_folder(folder)

    def test_example_file_is_valid(self):
        self.assertEqual(check_folder(Path(__file__).parent / "example"), ([], [], 2))

    def test_status_only_file_is_valid(self):
        errors, _, count = self.check({"saves-2026-01-03.jsonl": [STATUS | {"posts_in_file": 0}]})
        self.assertEqual((errors, count), ([], 0))

    def test_second_run_on_the_same_day(self):
        errors, _, _ = self.check({"saves-2026-01-03-2.jsonl": [STATUS, POST]})
        self.assertEqual(errors, [])

    def test_wrong_post_count(self):
        errors, _, _ = self.check({"saves-2026-01-03.jsonl": [STATUS, POST, POST | {"media_id": "2"}]})
        self.assertIn("status says 1 posts, file has 2", errors[0])

    def test_broken_line(self):
        errors, _, _ = self.check({"archive-part-1.jsonl": [POST, '{"media_id": "2"']})
        self.assertIn("line 2: not valid JSON", errors[0])

    def test_missing_field(self):
        post = {k: v for k, v in POST.items() if k != "transcript"}
        errors, _, _ = self.check({"archive-part-1.jsonl": [post]})
        self.assertIn("missing ['transcript']", errors[0])

    def test_repeated_post_is_a_warning(self):
        errors, warnings, _ = self.check({"archive-part-1.jsonl": [POST], "saves-2026-01-03.jsonl": [STATUS, POST]})
        self.assertEqual((errors, len(warnings)), ([], 1))

    def test_file_too_big(self):
        post = POST | {"caption_description": "x" * MAX_BYTES}
        errors, _, _ = self.check({"archive-part-1.jsonl": [post]})
        self.assertIn("over 10 MB", errors[0])

    def test_empty_folder(self):
        self.assertIn("no archive-part", self.check({})[0][0])


if __name__ == "__main__":
    unittest.main()
