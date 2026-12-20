"""Tests for grind.py — run with: python -m unittest -v"""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import grind


def entry(days_ago: int, pattern: str = "hashmap", title: str = "Two Sum",
          difficulty: str = "easy", review: bool = False) -> dict:
    return {
        "title": title,
        "difficulty": difficulty,
        "pattern": pattern,
        "minutes": 15,
        "date": (date.today() - timedelta(days=days_ago)).isoformat(),
        "review": review,
    }


class TestStreaks(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(grind.current_streak([]), 0)
        self.assertEqual(grind.longest_streak([]), 0)

    def test_three_day_streak(self):
        entries = [entry(0), entry(1), entry(2)]
        self.assertEqual(grind.current_streak(entries), 3)
        self.assertEqual(grind.longest_streak(entries), 3)

    def test_gap_breaks_streak(self):
        entries = [entry(0), entry(2), entry(3), entry(4)]
        self.assertEqual(grind.current_streak(entries), 1)
        self.assertEqual(grind.longest_streak(entries), 3)

    def test_streak_alive_from_yesterday(self):
        entries = [entry(1), entry(2)]
        self.assertEqual(grind.current_streak(entries), 2)


class TestSuggestion(unittest.TestCase):
    def test_least_touched_pattern_wins(self):
        entries = [entry(0, "hashmap"), entry(1, "hashmap"),
                   entry(2, "two-pointers")]
        # everything else is at 0; earliest in learning order among
        # untouched patterns after hashmap/two-pointers is sliding-window
        self.assertEqual(grind.suggest_next_pattern(entries), "sliding-window")

    def test_stats_shape(self):
        s = grind.stats([entry(0, review=True), entry(1, difficulty="medium")])
        self.assertEqual(s["total"], 2)
        self.assertEqual(s["by_difficulty"]["easy"], 1)
        self.assertEqual(s["by_difficulty"]["medium"], 1)
        self.assertEqual(s["review_queue"], ["Two Sum"])


class TestExport(unittest.TestCase):
    def test_summary_counts_and_sections(self):
        entries = [entry(0, "hashmap", "Two Sum", "easy"),
                   entry(1, "hashmap", "Valid Anagram", "easy", review=True),
                   entry(2, "binary-search", "Binary Search", "easy")]
        text = grind.export_summary(entries)
        self.assertIn("Total solved: **3**", text)
        self.assertIn("Current streak: **3 day(s)**", text)
        self.assertIn("- easy: 3", text)
        self.assertIn("- hashmap: 2", text)
        self.assertIn("- binary-search: 1", text)
        self.assertIn("- stack: 0", text)
        self.assertIn("Next to practise: **two-pointers**", text)
        self.assertIn("- [ ] Valid Anagram", text)

    def test_empty_summary(self):
        text = grind.export_summary([])
        self.assertIn("Total solved: **0**", text)
        self.assertIn("Current streak: **0 day(s)**", text)
        self.assertNotIn("Review queue", text)


class TestReviewDone(unittest.TestCase):
    def test_mark_reviewed_clears_flag(self):
        entries = [entry(0, review=True), entry(1, title="Valid Anagram")]
        self.assertTrue(grind.mark_reviewed(entries, "two sum"))
        self.assertFalse(entries[0]["review"])
        self.assertEqual(grind.stats(entries)["review_queue"], [])

    def test_mark_reviewed_missing(self):
        entries = [entry(0, review=True)]
        self.assertFalse(grind.mark_reviewed(entries, "Binary Search"))
        self.assertFalse(grind.mark_reviewed(entries, "Two Sum".replace("Two", "Three")))
        self.assertTrue(entries[0]["review"])


class TestLoadEntries(unittest.TestCase):
    def test_missing_file_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(grind.load_entries(Path(tmp) / "nope.json"), [])

    def test_corrupt_file_raises_instead_of_wiping_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grind_data.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                grind.load_entries(path)
            # The corrupt file is left untouched for manual recovery.
            self.assertEqual(path.read_text(encoding="utf-8"), "{not json")

    def test_non_list_json_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grind_data.json"
            path.write_text('{"title": "Two Sum"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                grind.load_entries(path)


class TestEntryValidation(unittest.TestCase):
    def test_add_entry_rejects_empty_title_and_bad_minutes(self):
        entries = []
        for kwargs in ({"title": "   "}, {"title": "Two Sum", "minutes": 0},
                       {"title": "Two Sum", "minutes": -30},
                       {"title": "Two Sum", "minutes": True},
                       {"title": "Two Sum", "difficulty": "bogus"},
                       {"title": "Two Sum", "pattern": "bogus"}):
            args = {"difficulty": "easy", "pattern": "hashmap", **kwargs}
            title = args.pop("title")
            with self.assertRaises(ValueError, msg=str(kwargs)):
                grind.add_entry(entries, title, **args)
        self.assertEqual(entries, [])

    def test_add_entry_normalises_case_and_whitespace(self):
        entries = []
        entry = grind.add_entry(entries, "  Two Sum ", "Easy", " HashMap ", minutes=12)
        self.assertEqual(entry["title"], "Two Sum")
        self.assertEqual(entry["difficulty"], "easy")
        self.assertEqual(entry["pattern"], "hashmap")

    def test_malformed_entries_raise_with_position_not_traceback(self):
        payloads = [
            "[42]",
            '[{"title": "Two Sum"}]',
            '[{"title": 123, "difficulty": "easy", "pattern": "hashmap", "date": "2026-11-01"}]',
            '[{"title": "T", "difficulty": "easy", "pattern": "hashmap", "date": "20261101"}]',
            '[{"title": "T", "difficulty": "easy", "pattern": "hashmap", "date": "not-a-date"}]',
            '[{"title": "T", "difficulty": "easy", "pattern": "hash-map", "date": "2026-11-01"}]',
            '[{"title": "T", "difficulty": "easy", "pattern": "hashmap", "date": "2026-11-01", "minutes": -5}]',
            '[{"title": "T", "difficulty": "easy", "pattern": "hashmap", "date": "2026-11-01", "review": "yes"}]',
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grind_data.json"
            for payload in payloads:
                path.write_text(payload, encoding="utf-8")
                with self.assertRaises(ValueError, msg=payload) as ctx:
                    grind.load_entries(path)
                self.assertIn("entry #1", str(ctx.exception))

    def test_hand_edited_entry_is_normalised_and_defaults_filled(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grind_data.json"
            path.write_text(
                '[{"title": " Two Sum ", "difficulty": "Easy",'
                ' "pattern": "HashMap", "date": "2026-11-01"}]',
                encoding="utf-8")
            (entry,) = grind.load_entries(path)
            self.assertEqual(entry["title"], "Two Sum")
            self.assertEqual(entry["difficulty"], "easy")
            self.assertEqual(entry["pattern"], "hashmap")
            self.assertIsNone(entry["minutes"])
            self.assertFalse(entry["review"])
            # And stats no longer undercounts the capitalised difficulty.
            self.assertEqual(grind.stats([entry])["by_difficulty"]["easy"], 1)


if __name__ == "__main__":
    unittest.main()
