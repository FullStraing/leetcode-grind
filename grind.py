#!/usr/bin/env python3
"""
grind — a tiny CLI to keep a daily LeetCode grind alive.

Logs solved problems to a local JSON file, computes your current
streak (consecutive days with >= 1 solve) and suggests what pattern
to practise next, based on which patterns you have touched least.

No dependencies. Python 3.10+.

Examples:
    python grind.py add "Two Sum" easy hashmap
    python grind.py add "Group Anagrams" medium hashmap --minutes 25
    python grind.py stats
    python grind.py next
    python grind.py review
    python grind.py review --done "Two Sum"   # mark a problem reviewed
    python grind.py export          # Markdown summary of the grind so far
    python grind.py export --file SUMMARY.md
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

DATA_FILE = Path(__file__).with_name("grind_data.json")

# Core patterns for SWE interviews, roughly in learning order.
PATTERNS = [
    "hashmap",
    "two-pointers",
    "sliding-window",
    "binary-search",
    "stack",
    "linked-list",
    "trees",
    "graphs",
    "heap",
    "backtracking",
    "dynamic-programming",
    "greedy",
]

DIFFICULTIES = ("easy", "medium", "hard")


def load_entries(path: Path = DATA_FILE) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        # Never fall back to [] here: the next `add` would save that empty
        # list over the file and silently erase the whole grind history.
        raise ValueError(
            f"{path} is not valid JSON ({exc}); fix or move it aside, "
            "refusing to overwrite it"
        ) from exc
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON list of entries")
    for i, entry in enumerate(data, 1):
        _validate_entry(entry, f"{path} entry #{i}", "; fix or move the file aside")
    return data


def _validate_entry(entry, where: str, hint: str = "") -> dict:
    """Enforce the entry shape stats/streaks assume, normalising in place.

    A hand-edited or half-written entry must fail here with its position,
    not as a KeyError/TypeError traceback inside stats — and a basic-format
    date (20261116) must not slip in, since current_streak compares date
    strings while longest_streak parses them, so the two would disagree.
    """
    def fail(reason: str):
        raise ValueError(f"{where}: {reason}{hint}")

    if not isinstance(entry, dict):
        fail("must be an object")
    title = entry.get("title")
    if not isinstance(title, str) or not title.strip():
        fail("title must be a non-empty string")
    entry["title"] = title.strip()
    for field, allowed in (("difficulty", DIFFICULTIES), ("pattern", PATTERNS)):
        value = entry.get(field)
        if not isinstance(value, str) or value.strip().lower() not in allowed:
            fail(f"{field} must be one of: {', '.join(allowed)}")
        entry[field] = value.strip().lower()
    minutes = entry.get("minutes")
    if minutes is not None and (
        not isinstance(minutes, int) or isinstance(minutes, bool) or minutes <= 0
    ):
        fail("minutes must be a positive whole number")
    entry.setdefault("minutes", None)
    raw_date = entry.get("date")
    try:
        parsed = date.fromisoformat(raw_date)
    except (TypeError, ValueError):
        fail("date must be YYYY-MM-DD")
    if parsed.isoformat() != raw_date:
        fail("date must be YYYY-MM-DD")
    if "review" in entry and not isinstance(entry["review"], bool):
        fail("review must be true or false")
    entry.setdefault("review", False)
    return entry


def save_entries(entries: list[dict], path: Path = DATA_FILE) -> None:
    path.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def add_entry(entries: list[dict], title: str, difficulty: str,
              pattern: str, minutes: int | None = None,
              on: date | None = None, review: bool = False) -> dict:
    # Validate before appending so a rejected add leaves entries untouched.
    # cmd_add pre-checks difficulty/pattern for a friendlier message, but
    # an empty title or non-positive minutes only get caught here.
    entry = _validate_entry({
        "title": title,
        "difficulty": difficulty,
        "pattern": pattern,
        "minutes": minutes,
        "date": (on or date.today()).isoformat(),
        "review": bool(review),
    }, "new entry")
    entries.append(entry)
    return entry


def current_streak(entries: list[dict], today: date | None = None) -> int:
    """Consecutive days ending today (or yesterday) with at least one solve."""
    days = {e["date"] for e in entries}
    if not days:
        return 0
    cursor = today or date.today()
    # A streak is still alive if yesterday was the last active day.
    if cursor.isoformat() not in days:
        cursor -= timedelta(days=1)
    streak = 0
    while cursor.isoformat() in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def longest_streak(entries: list[dict]) -> int:
    days = sorted({date.fromisoformat(e["date"]) for e in entries})
    if not days:
        return 0
    best = run = 1
    for prev, cur in zip(days, days[1:]):
        run = run + 1 if (cur - prev).days == 1 else 1
        best = max(best, run)
    return best


def suggest_next_pattern(entries: list[dict]) -> str:
    """Least-practised pattern; ties break by learning order."""
    counts = Counter(e["pattern"] for e in entries)
    return min(PATTERNS, key=lambda p: (counts.get(p, 0), PATTERNS.index(p)))


def stats(entries: list[dict]) -> dict:
    by_diff = Counter(e["difficulty"] for e in entries)
    by_pattern = Counter(e["pattern"] for e in entries)
    return {
        "total": len(entries),
        "current_streak": current_streak(entries),
        "longest_streak": longest_streak(entries),
        "by_difficulty": {d: by_diff.get(d, 0) for d in DIFFICULTIES},
        "by_pattern": dict(by_pattern.most_common()),
        "review_queue": [e["title"] for e in entries if e.get("review")],
        "next_pattern": suggest_next_pattern(entries),
    }


def cmd_add(args: argparse.Namespace) -> int:
    if args.difficulty.lower() not in DIFFICULTIES:
        print(f"difficulty must be one of: {', '.join(DIFFICULTIES)}", file=sys.stderr)
        return 2
    if args.pattern.lower() not in PATTERNS:
        print(f"pattern must be one of: {', '.join(PATTERNS)}", file=sys.stderr)
        return 2
    entries = load_entries()
    entry = add_entry(entries, args.title, args.difficulty, args.pattern,
                      minutes=args.minutes, review=args.review)
    save_entries(entries)
    s = stats(entries)
    print(f"Logged: {entry['title']} ({entry['difficulty']}, {entry['pattern']})")
    print(f"Streak: {s['current_streak']} day(s) · Total solved: {s['total']}")
    return 0


def cmd_stats(_: argparse.Namespace) -> int:
    s = stats(load_entries())
    print(f"Total solved:    {s['total']}")
    print(f"Current streak:  {s['current_streak']} day(s)")
    print(f"Longest streak:  {s['longest_streak']} day(s)")
    diff = s["by_difficulty"]
    print(f"By difficulty:   easy {diff['easy']} · medium {diff['medium']} · hard {diff['hard']}")
    if s["by_pattern"]:
        print("By pattern:      " + ", ".join(f"{k} {v}" for k, v in s["by_pattern"].items()))
    print(f"Next to practise: {s['next_pattern']}")
    return 0


def cmd_next(_: argparse.Namespace) -> int:
    entries = load_entries()
    pattern = suggest_next_pattern(entries)
    print(f"Practise next: {pattern}")
    print("Why: it's your least-touched pattern so far.")
    return 0


def export_summary(entries: list[dict]) -> str:
    """Markdown summary of the grind so far — paste it anywhere."""
    s = stats(entries)
    lines = ["# LeetCode grind — summary", ""]
    lines.append(f"Total solved: **{s['total']}**")
    lines.append(f"Current streak: **{s['current_streak']} day(s)** · "
                 f"Longest: **{s['longest_streak']} day(s)**")
    lines.append("")
    lines.append("## By difficulty")
    lines.append("")
    for d in DIFFICULTIES:
        lines.append(f"- {d}: {s['by_difficulty'][d]}")
    lines.append("")
    lines.append("## By pattern")
    lines.append("")
    for pattern, count in s["by_pattern"].items():
        lines.append(f"- {pattern}: {count}")
    for pattern in PATTERNS:
        if pattern not in s["by_pattern"]:
            lines.append(f"- {pattern}: 0")
    lines.append("")
    lines.append(f"Next to practise: **{s['next_pattern']}**")
    if s["review_queue"]:
        lines.append("")
        lines.append("## Review queue")
        lines.append("")
        for title in s["review_queue"]:
            lines.append(f"- [ ] {title}")
    lines.append("")
    return "\n".join(lines)


def cmd_export(args: argparse.Namespace) -> int:
    text = export_summary(load_entries())
    if args.file:
        Path(args.file).write_text(text, encoding="utf-8")
        print(f"Wrote summary to {args.file}")
    else:
        print(text, end="")
    return 0


def mark_reviewed(entries: list[dict], title: str) -> bool:
    """Clear the review flag of the first entry matching title.

    Matching is case-insensitive. Returns True when an entry was
    cleared, False when nothing in the review queue matched.
    """
    wanted = title.strip().lower()
    for e in entries:
        if e["title"].lower() == wanted and e.get("review"):
            e["review"] = False
            return True
    return False


def cmd_review(args: argparse.Namespace) -> int:
    entries = load_entries()
    if args.done:
        if mark_reviewed(entries, args.done):
            save_entries(entries)
            print(f"Reviewed: {args.done} — cleared from the re-solve queue.")
            return 0
        print(f"Not in the review queue: {args.done}", file=sys.stderr)
        return 1
    queue = stats(entries)["review_queue"]
    if not queue:
        print("Review queue is empty. Flag a problem with --review when you add it.")
        return 0
    print("Re-solve these without looking at your old solution:")
    for i, title in enumerate(queue, 1):
        print(f"  {i}. {title}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="grind", description="Daily LeetCode grind tracker")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("add", help="log a solved problem")
    a.add_argument("title")
    a.add_argument("difficulty", help="easy | medium | hard")
    a.add_argument("pattern", help="one of: " + ", ".join(PATTERNS))
    a.add_argument("--minutes", type=int, default=None)
    a.add_argument("--review", action="store_true", help="flag for spaced re-solve")
    a.set_defaults(func=cmd_add)

    s = sub.add_parser("stats", help="totals, streaks and breakdown")
    s.set_defaults(func=cmd_stats)

    n = sub.add_parser("next", help="suggest the next pattern to practise")
    n.set_defaults(func=cmd_next)

    r = sub.add_parser("review", help="show the re-solve queue")
    r.add_argument("--done", default=None, metavar="TITLE",
                   help="mark a problem as reviewed and remove it from the queue")
    r.set_defaults(func=cmd_review)

    e = sub.add_parser("export", help="print a Markdown summary of the grind")
    e.add_argument("--file", default=None, help="write the summary to a file")
    e.set_defaults(func=cmd_export)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
