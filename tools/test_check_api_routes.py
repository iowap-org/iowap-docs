#!/usr/bin/env python3
"""Self-test for tools/check_api_routes.py (unittest, no server dependency).

Exercises the --fix remediation helpers against a synthetic OpenAPI route
set: row insertion into an existing section table, generated sections
(spacing included), and the report-only contract for rows --fix must
never touch.
"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from check_api_routes import (  # noqa: E402
    _new_section_meta,
    _new_section_point,
    _row,
    apply_fix,
    evaluate,
    sections,
)


def code_for(pairs) -> dict:
    """{(METHOD, path): {'ops': [...], 'summary': str}} route set."""
    return {
        (method, path): {"ops": ["op"], "summary": summary}
        for (method, path, summary) in pairs
    }


DOC = """# API Reference

## A — `/relay/v2/a`

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/relay/v2/a/one` | session | One |

## Worked examples (cURL)

Examples text.
"""


def run_fix(doc: str, pairs) -> str:
    lines = doc.splitlines()
    code = code_for(pairs)
    res = dict(evaluate(code, lines), lines=lines)
    assert res["missing"], "test expects missing routes"
    new_text, inserted = apply_fix(code, res)
    return new_text


class FixTest(unittest.TestCase):
    def test_row_into_existing_section_with_dominant_auth(self):
        text = run_fix(
            DOC,
            [
                ("GET", "/relay/v2/a/two", "Two"),
                ("POST", "/relay/v2/a/one", "One write"),
            ],
        )
        self.assertIn("| POST | `/relay/v2/a/one` | session | One write |", text)
        self.assertIn("| GET | `/relay/v2/a/two` | session | Two |", text)
        # rows land inside section A, ahead of the trailing examples section
        self.assertLess(text.index("`/relay/v2/a/one`"), text.index("## Worked examples"))
        # deterministic row order: sorted by path, then method
        self.assertLess(text.index("`/relay/v2/a/one`"), text.index("`/relay/v2/a/two`"))

    def test_new_section_with_clean_spacing(self):
        text = run_fix(DOC, [("GET", "/relay/v2/federation/subscriptions", "Fed pull")])
        self.assertIn("## Federation — `/relay/v2/federation`", text)
        self.assertIn("| GET | `/relay/v2/federation/subscriptions` | (auto — verify) | Fed pull |", text)
        # exactly one blank line above the generated heading and below the table
        self.assertIn("\n\n## Federation", text)
        self.assertIn("| GET | `/relay/v2/federation/subscriptions` | (auto — verify) | Fed pull |\n\n## Worked examples", text)
        self.assertNotIn("\n\n\n", text)

    def test_gate_green_after_fix(self):
        text = run_fix(
            DOC,
            [
                ("GET", "/relay/v2/a/two", "Two"),
                ("GET", "/relay/v2/federation/subscriptions", "Fed pull"),
            ],
        )
        code = code_for(
            [
                ("GET", "/relay/v2/a/one", "One"),
                ("GET", "/relay/v2/a/two", "Two"),
                ("GET", "/relay/v2/federation/subscriptions", "Fed pull"),
            ]
        )
        res = evaluate(code, text.splitlines())
        self.assertFalse(res["missing"])
        self.assertFalse(res["offend_fail"])

    def test_fix_never_rewrites_unknown_rows(self):
        ghost = "| GET | `/relay/v2/a/ghost` | session | Ghost |"
        doc = DOC.replace(
            "| GET | `/relay/v2/a/one` | session | One |",
            "| GET | `/relay/v2/a/one` | session | One |\n" + ghost,
        )
        lines = doc.splitlines()
        code = code_for([("GET", "/relay/v2/a/two", "Two")])
        res = dict(evaluate(code, lines), lines=lines)
        new_text, _ = apply_fix(code, res)
        # the UNKNOWN row (no marker) is untouched: --fix only inserts
        self.assertIn(ghost, new_text)
        self.assertIn("| GET | `/relay/v2/a/two` | session | Two |", new_text)

    def test_three_column_section_stays_three_column(self):
        doc = DOC.replace(
            "| Method | Path | Auth | Purpose |",
            "| Method | Path | Purpose |",
        ).replace(
            "| GET | `/relay/v2/a/one` | session | One |",
            "| GET | `/relay/v2/a/one` | One |",
        )
        text = run_fix(doc, [("DELETE", "/relay/v2/a/one", "Remove one")])
        self.assertIn("| DELETE | `/relay/v2/a/one` | Remove one |", text)
        self.assertNotIn("session | Remove one", text)

    def test_section_helpers(self):
        lines = DOC.splitlines()
        secs = sections(lines)
        by_prefix = {s["prefix"]: s for s in secs if s["prefix"]}
        self.assertEqual(by_prefix["/relay/v2/a"]["dominant_auth"], "session")
        self.assertEqual(
            _new_section_meta("/relay/v2/federation/subscriptions"),
            ("/relay/v2/federation", "Federation"),
        )
        point = _new_section_point(secs, len(lines))
        self.assertEqual(lines[point], "## Worked examples (cURL)")

    def test_row_cell_purpose_pipe_escaping(self):
        row = _row("GET", "/relay/v2/x", ["session"], "a | b")
        self.assertEqual(row, "| GET | `/relay/v2/x` | session | a \\| b |")


if __name__ == "__main__":
    unittest.main(verbosity=2)
