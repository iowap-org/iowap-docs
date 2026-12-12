#!/usr/bin/env python3
"""Self-test for tools/check_doc_hygiene.py (unittest, no deps).

Runs the checker's scan function against synthetic snippets; every rule
is proven from both sides (finding + clean counterpart).
"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from check_doc_hygiene import check_text  # noqa: E402

FOUR_COL = (
    "| A | B | C | D |\n"
    "|---|---|---|---|\n"
)


class TaskIdTest(unittest.TestCase):
    def test_prose_task_id_flags(self):
        f = check_text("| `route` | Manage temporary bridge routes (T-136). |\n", "x/y.md")
        self.assertEqual([c for c, _, _ in f], ["tids"])

    def test_code_span_identifier_allowed(self):
        # file names / verbatim identifiers render as code — not prose
        self.assertEqual(check_text("covered by `tests/test_t046_busy_slots.py`\n", "x/y.md"), [])

    def test_fenced_block_allowed(self):
        text = "```\n# migration note: since T-123\n```\n"
        self.assertEqual(check_text(text, "x/y.md"), [])

    def test_exempt_draft(self):
        f = check_text("Historie: T-094 bis T-105.\n", "docs/format-discussion-draft.md")
        self.assertEqual(f, [])

    def test_capture_prefix_exempt(self):
        f = check_text("| cap | Packs files (T-135). |\n", "captures/capabilities-20261016.md")
        self.assertEqual(f, [])

    def test_suffixed_prose_task_id_flags(self):
        # the old bare form missed suffixed ids (T-061E/T-061F blindspot)
        for form in ("T-061E", "T-061F", "T-278A"):
            f = check_text(f"## Bundle delivery guarantee ({form})\n", "x/y.md")
            self.assertEqual([c for c, _, _ in f], ["tids"], form)

    def test_suffixed_code_span_identifier_allowed(self):
        # file names / verbatim identifiers render as code — not prose
        self.assertEqual(
            check_text("tracked as `T-061F` in the internal board\n", "x/y.md"), [])

    def test_deliberately_narrow_no_flag(self):
        # single uppercase suffix only: lowercase (T-005g) or multi-letter
        # (T-123AB) suffixes and 2-digit ids stay unflagged by design
        self.assertEqual(
            check_text("see T-005g, note T-123AB, ask T-12\n", "x/y.md"), [])


class TableShapeTest(unittest.TestCase):
    def test_short_row_flags(self):
        text = FOUR_COL + "| [one](a.md) | two |\n"
        f = check_text(text, "x/y.md")
        self.assertEqual([c for c, _, _ in f], ["tables"])

    def test_wide_row_flags(self):
        text = FOUR_COL + "| a | b | c | d | e | f | g | h |\n"
        f = check_text(text, "x/y.md")
        self.assertEqual(f and f[0][0], "tables")

    def test_escaped_and_code_pipes_ok(self):
        ok = FOUR_COL + "| `src` | all | rung `inline` \\| `artifact` \\| `bridge` | digest |\n"
        # escaped pipes never split cells -> row stays 4 columns
        self.assertEqual(check_text(ok, "x/y.md"), [])

    def test_raw_pipe_inside_code_spans_flags(self):
        bad = FOUR_COL + "| Port in use | `ss -lntp | grep X`, stop |\n"
        f = check_text(bad, "x/y.md")
        self.assertEqual(f and f[0][0], "tables")


class LanguageTest(unittest.TestCase):
    def test_german_only_word_flags(self):
        f = check_text("The form sets the interpreter **halbautomatisch per dropdown**.\n", "x/y.md")
        self.assertEqual([c for c, _, _ in f], ["language"])

    def test_two_function_words_flag(self):
        f = check_text("Fehlt node, trägt das Envelope den Hinweis.\n", "x/y.md")
        self.assertEqual([c for c, _, _ in f], ["language"])

    def test_clean_english_passes(self):
        good = (
            "If the node is missing, the `missing_interpreter` envelope carries the hint.\n"
            "| `.py` | `python` | installable (hint) — resolves via the Windows Store |\n"
        )
        self.assertEqual(check_text(good, "x/y.md"), [])

    def test_umlaut_plus_function_word_flags(self):
        f = check_text("Rückgabe: ok, rc, upgraded_packages, errors.\n", "x/y.md")
        self.assertEqual([c for c, _, _ in f], ["language"])

    def test_english_false_positive_not_flagged(self):
        # 'die' as an English word alone does not flag (needs company/umlaut)
        self.assertEqual(check_text("The die is cast for this release.\n", "x/y.md"), [])


class FenceBoundaryTest(unittest.TestCase):
    def test_codesets_dont_confuse_table_scan(self):
        text = (
            "```bash\n"
            "echo | pipe\n"
            "```\n" + FOUR_COL + "| a | b | c | d |\n"
        )
        self.assertEqual(check_text(text, "x/y.md"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
