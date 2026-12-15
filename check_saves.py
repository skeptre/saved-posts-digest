"""Check the files Muse leaves for Claude.

Usage: python3 check_saves.py path/to/folder
Exits with 1 if anything would break the digest.
"""
import json
import re
import sys
from pathlib import Path

MAX_BYTES = 10_000_000  # Claude's Drive connection refused a 13.9 MB file
STATUS_FIELDS = {"record", "run_date", "posts_in_file", "total_saved", "retrievable", "problems"}
POST_FIELDS = {
    "media_id", "permalink", "username", "date", "post_type", "media_type",
    "collections", "hashtags", "caption_description", "transcript",
    "on_screen_text", "content_narrative", "actual_message_core_insight",
}


def read_records(path):
    """Return (records, errors) for a file with one JSON object per line."""
    records, errors = [], []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            errors.append(f"line {number}: not valid JSON ({error.msg})")
            continue
        if isinstance(record, dict):
            records.append(record)
        else:
            errors.append(f"line {number}: not a JSON object")
    return records, errors


def check_status(path, records):
    """Check line 1 of a weekly file against the file itself."""
    if not records or records[0].get("record") != "status":
        return ["line 1 is not a status record"]
    status, errors = records[0], []
    missing = STATUS_FIELDS - status.keys()
    if missing:
        errors.append(f"status record is missing {sorted(missing)}")
    if status.get("posts_in_file") != len(records) - 1:
        errors.append(f"status says {status.get('posts_in_file')} posts, file has {len(records) - 1}")
    if status.get("run_date") != path.stem.removeprefix("saves-")[:10]:  # ignore a -2 suffix
        errors.append(f"run_date {status.get('run_date')} does not match the file name")
    return errors


def check_folder(folder):
    """Return (errors, warnings, post_count) for every hand-off file in a folder."""
    errors, warnings, first_seen, count = [], [], {}, 0
    paths = sorted(p for p in Path(folder).glob("*.jsonl") if re.match(r"(archive-part|saves)-", p.name))
    if not paths:
        errors.append("no archive-part-*.jsonl or saves-*.jsonl files found")
    for path in paths:
        if path.stat().st_size > MAX_BYTES:
            errors.append(f"{path.name}: over 10 MB, split it into smaller parts")
        records, problems = read_records(path)
        if path.name.startswith("saves-"):
            problems += check_status(path, records)
            records = [r for r in records if r.get("record") != "status"]
        for position, post in enumerate(records, start=1):
            count += 1
            missing = POST_FIELDS - post.keys()
            if missing:
                problems.append(f"post {position} is missing {sorted(missing)}")
            key = post.get("media_id") or post.get("permalink")
            if not key:
                problems.append(f"post {position} has no media_id or permalink")
            elif key in first_seen:
                warnings.append(f"{path.name}: post {key} is already in {first_seen[key]}")
            else:
                first_seen[key] = path.name
        errors += [f"{path.name}: {problem}" for problem in problems]
    return errors, warnings, count


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 check_saves.py path/to/folder")
    errors, warnings, count = check_folder(sys.argv[1])
    for text in errors:
        print("ERROR  ", text)
    for text in warnings:
        print("WARNING", text)
    print(f"{count} posts, {len(errors)} errors, {len(warnings)} warnings")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
