"""Turn one digest log into Obsidian notes.

Creates <section>/<week and dates>/ with one note per saved post and one digest.
Only creates new files, never changes an existing one.

Usage:
  python3 to_obsidian.py LOG SAVES_FOLDER SECTION_FOLDER [--hub NOTE]

Example:
  python3 to_obsidian.py example/digest-log-2026-01-03.json example "MyVault/Saved Posts"
"""
import argparse
import datetime as dt
import json
import re
from pathlib import Path

MEDIA = {"CAROUSEL": "carousel", "VIDEO": "reel", "IMAGE": "photo"}
POST_LINK = re.compile(r"https://www\.instagram\.com/[\w./-]+")


def plain(text):
    """Make text from strangers harmless: no links, tags, HTML or code that Obsidian could run."""
    text = str(text).replace("`", "'").replace("<", "&lt;")
    return re.sub(r"([\[\]#])", r"\\\1", text).strip()


def one_line(text):
    return " ".join(plain(text).split())


def fenced(text):
    return "~~~~text\n" + str(text).replace("~~~~", "~~~").strip() + "\n~~~~"


def link(url):
    """Markdown link to the post, or nothing if it is not an Instagram address."""
    return f"[post]({url})" if POST_LINK.fullmatch(url or "") else ""


def week_folder(day):
    monday = day - dt.timedelta(days=day.weekday())
    sunday = monday + dt.timedelta(days=6)
    year, week, _ = day.isocalendar()
    start = f"{monday.day}" if monday.month == sunday.month else f"{monday.day} {monday:%b}"
    return f"{year} Week {week:02d} ({start}-{sunday.day} {sunday:%b})"


def read_saves(path):
    """Return (run date, posts) for one weekly file."""
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]
    return dt.date.fromisoformat(records[0]["run_date"]), records[1:]


class Notes:
    """Creates notes and keeps every note name unique in the vault."""

    def __init__(self, section):
        self.section = section
        vault = next((p for p in [section, *section.parents] if (p / ".obsidian").is_dir()), section)
        self.names = {p.stem.casefold() for p in vault.rglob("*.md")}

    def pick_name(self, title):
        base = " ".join(re.sub(r'[\\/:*?"<>|#^\[\]`]', " ", title).split()).strip(". ")[:80].strip(". ")
        name, n = base or "Saved post", 2
        while name.casefold() in self.names:
            name, n = f"{base or 'Saved post'} {n}", n + 1
        self.names.add(name.casefold())
        return name

    def create(self, day, name, text):
        folder = self.section / week_folder(day)
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / f"{name}.md", "x", encoding="utf-8") as out:
            out.write(text)


def post_note(post, name, day, digest, kept):
    user, url = post.get("username") or "unknown", post.get("permalink") or ""
    posted = re.match(r"\d{4}-\d{2}-\d{2}", post.get("date") or "")
    head = [
        "---", "type: saved-post", "source: instagram", f"url: {json.dumps(url)}",
        f"author: {json.dumps('@' + user)}", f"posted: {posted.group() if posted else ''}",
        f"captured: {day}", f"created: {day}", f"collections: {json.dumps(post.get('collections') or [])}",
        f"media: {MEDIA.get(post.get('media_type'), 'photo')}", "tags: [saved-posts]",
        f"kept: {str(kept).lower()}", "status: processed", "---",
    ]
    body = [f"# {name}", f"By @{one_line(user)} {link(url)}".strip(),
            "## Summary", plain(post.get("actual_message_core_insight") or "No summary available.")]
    if post.get("content_narrative"):
        body += ["## What it shows", plain(post["content_narrative"])]
    raw = [("Caption", post.get("caption_description")),
           ("On screen", "\n".join(post.get("on_screen_text") or [])),
           ("Transcript", post.get("transcript"))]
    if any(text for _, text in raw):
        body.append("## Raw text")
    for label, text in raw:
        if text:
            body += [f"**{label}**", fenced(text)]
    body += ["## My notes", f"Back to [[{digest}]]"]
    return "\n".join(head) + "\n\n" + "\n\n".join(body) + "\n"


def digest_note(log, day, name, names, hub):
    kept, old = log.get("kept") or [], log.get("old_idea")
    lines = ["---", "type: saved-post-digest", "tags: [saved-posts, digest]", "source: instagram-saved-posts",
             f"created: {day}", f"week: {json.dumps(' '.join(week_folder(day).split()[:3]))}",
             f"new_saves: {len(names)}", f"worth_keeping: {len(kept)}", "---", "",
             f"# {name}", "", f"{len(names)} new saves, {len(kept)} worth keeping.", ""]
    if kept:
        lines.append("## Worth keeping")
        for item in kept:
            text = f"- [ ] [[{names[item['media_id']]}]]. {one_line(item['takeaway'])}"
            for label in ("try", "check"):
                if item.get(label):
                    text += f" {label.capitalize()}: {one_line(item[label])}"
            lines.append(text)
        lines.append("")
    if old:
        lines += ["## From the archive",
                  f"- [ ] **{one_line(old['title'])}** (@{one_line(old['username'])}). "
                  f"Why now: {one_line(old['why_now'])} Do: {one_line(old['do'])} {link(old.get('permalink'))}".rstrip(), ""]
    if names:
        lines += ["## Everything saved this week", *(f"- [[{n}]]" for n in names.values()), ""]
    if log.get("problems"):
        lines += ["## Problems", fenced(log["problems"]), ""]
    if hub:
        lines.append(f"Back to [[{hub}]]")
    return "\n".join(lines).rstrip() + "\n"


def build(log_path, saves_folder, section, hub=None):
    """Create the notes and return their names, digest last."""
    log = json.loads(log_path.read_text(encoding="utf-8"))
    log_day = dt.date.fromisoformat(re.search(r"\d{4}-\d{2}-\d{2}", log_path.name).group())
    notes, names, posts = Notes(section), {}, []
    digest = notes.pick_name(f"Digest {log_day}")
    skip, titles = set(log.get("skip") or []), log.get("titles") or {}
    for file_name in log["processed_files"]:
        day, records = read_saves(saves_folder / Path(file_name).name)
        for post in records:
            if post["media_id"] in skip or post["media_id"] in names:
                continue
            title = titles.get(post["media_id"]) or f"Post by {post.get('username')} {day}"
            names[post["media_id"]] = notes.pick_name(title)
            posts.append((day, post))
    log["kept"] = [item for item in log.get("kept") or [] if item["media_id"] in names]
    kept = {item["media_id"] for item in log["kept"]}
    for day, post in posts:
        name = names[post["media_id"]]
        notes.create(day, name, post_note(post, name, day, digest, post["media_id"] in kept))
    notes.create(log_day, digest, digest_note(log, log_day, digest, names, hub))
    return [*names.values(), digest]


def main():
    parser = argparse.ArgumentParser(description="Turn one digest log into Obsidian notes.")
    parser.add_argument("log", type=Path, help="digest-log-YYYY-MM-DD.json")
    parser.add_argument("saves_folder", type=Path, help="folder with the saves-*.jsonl files")
    parser.add_argument("section_folder", type=Path, help="folder in your vault, for example MyVault/Saved Posts")
    parser.add_argument("--hub", help="note to link back to, if you have one")
    args = parser.parse_args()
    for name in build(args.log, args.saves_folder, args.section_folder, args.hub):
        print("created", name)


if __name__ == "__main__":
    main()
