#!/usr/bin/env python3
"""Docs hygiene gate: status-quo-only task ids, table shape, English-only.

Scans git-tracked *.md (excluding legacy/). Three checks, line-based:

1. tids     — no task ids in prose (bare `T-123`, suffixed `T-061F`).
              Identifiers inside inline code spans or fenced blocks are
              fine (file names and verbatim output are not prose).
2. tables   — every markdown table row has the same number of *unescaped*
              pipes as its header. A pipe inside `code` spans or an escaped
              `\\|` never splits a cell; a raw pipe does (and renders broken).
3. language — English only: a heuristic German scan (a German-only word,
              or an umlaut word plus German function words on one line).

Deliberate exemptions live in EXEMPT below — only where the page's declared
purpose overrides the rule (the German working draft pending its
single-source-of-truth decision, and `captures/` — verbatim real relay
output, which must never be rewritten).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# exact relpath or 'rel/' prefix -> which checks to skip there
EXEMPT = {
    "docs/format-discussion-draft.md": {"tids", "language"},
    "captures/": {"tids", "language"},
}

# Bare zero-padded 3-digit id, optional single uppercase suffix (T-061F).
# Deliberately narrow: mixed-case or multi-letter suffixes and 2- or
# 4-digit ids would need widening only if such forms ever reach prose.
TID = re.compile(r"\bT-\d{3}[A-Z]?\b")

# German-only words (never legit in English prose) flag a line alone; common
# function words need company (>=2 distinct, or 1 + an umlaut word).
GER_ONLY = re.compile(
    r"\b(halbautomatisch|installierbar|inklusive|dezent|bzw\.?|fehlt|enthält|"
    r"heißt|prüfen|setzen|häßt)\b",
    re.I,
)
GER_SOFT = re.compile(
    r"\b(der|die|das|den|dem|des|und|oder|aber|ist|sind|nicht|seit|wird|"
    r"werden|wurde|kann|muss|müssen|wenn|dann|auch|noch|sehr)\b",
    re.I,
)
UML = re.compile(r"[äöüßÄÖÜ]")

DELIM = re.compile(r"^\s*\|[\s:\-|]*\|\s*$")


def _code_stripped(line: str) -> str:
    return re.sub(r"`[^`]*`", "", line)


def german_line(line: str) -> bool:
    text = _code_stripped(line)
    # german-only word alone; any umlaut word (english body text carries
    # none outside code spans); or two function words in company
    if GER_ONLY.search(text):
        return True
    if UML.search(text):
        return True
    return len(set(GER_SOFT.findall(text))) >= 2


def check_text(text: str, rel: str) -> list[tuple[str, int, str]]:
    """Return findings [(check, lineno, snippet)] for one file's content."""
    skips = set()
    for key, sk in EXEMPT.items():
        if key.endswith("/"):
            if rel.startswith(key):
                skips |= sk
        elif rel == key:
            skips |= sk
        elif rel.startswith(key + "/"):
            skips |= sk

    findings = []
    lines = text.splitlines()
    in_fence = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            i += 1
            continue

        if "tids" not in skips and TID.search(_code_stripped(line)):
            findings.append(("tids", i + 1, line.strip()[:100]))

        if "language" not in skips and german_line(line):
            findings.append(("language", i + 1, line.strip()[:100]))

        # table detection (unescaped pipes only)
        if line.lstrip().startswith("|") and i + 1 < len(lines) and DELIM.match(lines[i + 1]):
            ncols = len(re.findall(r"(?<!\\)\|", line))
            body, j = [], i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                body.append(j + 1)
                j += 1
            if "tables" not in skips:
                for ln in body:
                    n = len(re.findall(r"(?<!\\)\|", lines[ln - 1]))
                    if n != ncols:
                        findings.append(
                            ("tables", ln,
                             f"row has {n} pipes, header {ncols}"))
            i = j
            continue
        i += 1
    return findings


def tracked_md() -> list[str]:
    out = subprocess.run(["git", "ls-files", "*.md"], capture_output=True,
                         text=True, cwd=ROOT).stdout.split()
    return [f for f in out if not f.startswith("legacy/")]


def main() -> int:
    findings = []
    n = 0
    for rel in tracked_md():
        n += 1
        path = os.path.join(ROOT, rel)
        for check, ln, snippet in check_text(open(path, encoding="utf-8",
                                                  errors="replace").read(), rel):
            findings.append((rel, check, ln, snippet))
    for rel, check, ln, snippet in findings:
        print(f"{rel}:{ln}:[{check}] {snippet}")
    if findings:
        print(f"\n docs hygiene: {len(findings)} finding(s) in {n} files")
        return 1
    print(f"docs hygiene: clean ({n} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
