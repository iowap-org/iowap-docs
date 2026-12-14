#!/usr/bin/env python3
"""Docs drift gate: reference/api.md endpoint tables vs the relay's OpenAPI spec.

Generates the route set in-process from the iowap-server app
(`relay_server.main.app` -> `app.openapi()`), never starts a relay, and diffs
it against the METHOD/Path rows of the endpoint tables in the documentation.

Exit 0 = doc and code agree. Exit 1 = diff report (red PR).

Gate semantics:
- Every route in app.openapi() must be documented (MISSING = fail).
- A Method cell may combine methods via "/" (`GET/POST` maps to one path).
- A Path cell must be exactly one full path — no `/…/` or `·` fold rows
  (UNDOCUMENTED FOLD = fail; folded rows are how drift hides).
- Doc rows that are deliberately outside the schema (include_in_schema=False)
  say so in the Purpose cell via "not in openapi.json" and are skipped;
  without the marker an unmatched row fails (UNKNOWN = fail).

--fix (remediation for the weekly sync job, never part of the gate):
- Inserts MISSING routes as new endpoint rows and re-runs the gate
  in-process (exit 0 only when the resulting doc satisfies the gate).
- A row appends to the table of the section whose heading suffix
  (`## <Title> — <prefix>`) is the longest prefix match of the route
  (`root` covers the non-/relay paths). Without a matching section a new
  one is generated (leaf segment stripped, label from the prefix) ahead
  of the first trailing reference section.
- Purpose = the route's OpenAPI summary; Auth = the section's dominant
  Auth cell when the table carries one (a generated section always uses
  the four-column shape with `(auto — verify)` for review).
- Everything else (UNKNOWN, fold rows, duplicates) stays report-only —
  --fix never rewrites or removes curated doc content.

Local use (docs repo checkout next to a iowap-server checkout):
    python3 tools/check_api_routes.py --server ../iowap-server
    python3 tools/check_api_routes.py --server ../iowap-server --fix

The iowap-server checkout is inserted at sys.path[0]; the import needs no
`~/.relay/config.yaml` (missing file -> pydantic-settings defaults).
"""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Sequence

HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
METHOD_CELL_RE = re.compile(
    rf"^(?:{'|'.join(HTTP_METHODS)})(?:/(?:{'|'.join(HTTP_METHODS)}))*$"
)
FOLD_RE = re.compile(r"[…·]")
EXEMPT_MARKER = "not in openapi.json"
HEADING_RE = re.compile(r"^## (.+)$")
HEADING_SEPARATOR = " — "
NEW_SECTION_AUTH = "(auto — verify)"


def openapi_routes(server_dir: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """(METHOD, path) -> {'ops': [...], 'summary': str} from the FastAPI app."""
    sys.path.insert(0, str(server_dir.resolve()))
    from relay_server.main import app  # noqa: E402  (late import, path added)

    routes: dict[tuple[str, str], dict[str, Any]] = {}
    for path, ops in app.openapi()["paths"].items():
        for method, op in ops.items():
            m = method.upper()
            if m in HTTP_METHODS:
                routes.setdefault((m, path), {"ops": [], "summary": ""})
                entry = routes[(m, path)]
                entry["ops"].append(op.get("operationId", "?"))
                entry["summary"] = str(op.get("summary") or "").strip()
    return routes


def doc_rows(lines: Sequence[str]) -> tuple[list[tuple[int, str, str, str, str]], set[tuple[str, str]]]:
    """Parse endpoint rows -> (line_no, METHOD, path, section, purpose-ish tail)."""
    rows: list[tuple[int, str, str, str, str]] = []
    section = ""
    for line_no, line in enumerate(lines, start=1):
        if line.startswith("## "):
            section = line[3:].strip()
        if "|" not in line or line.strip().startswith("|-"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or not METHOD_CELL_RE.match(cells[0]):
            continue
        method_cell = cells[0].upper()
        path_cell = cells[1]
        tail = " | ".join(cells[2:])
        if not (path_cell.startswith("`") and path_cell.endswith("`")):
            rows.append(
                (line_no, method_cell, f"<UNWRAPPED>{path_cell}", section, tail)
            )
            continue
        path = path_cell[1:-1]
        rows.append((line_no, method_cell, path, section, tail))
    docset = {
        (m, p)
        for _, method_cell, p, _, _ in rows
        for m in method_cell.split("/")
        if not p.startswith("<UNWRAPPED>")
    }
    return rows, docset


def evaluate(code: dict[tuple[str, str], dict[str, Any]], lines: Sequence[str]) -> dict[str, Any]:
    """Pure diff of code routes vs doc rows (no printing)."""
    rows, docset = doc_rows(lines)

    missing = sorted(code.keys() - docset)
    unknown = docset - code.keys()
    rows_by_path: dict[str, list[tuple[int, str, str]]] = {}
    for line_no, method_cell, path, section, _ in rows:
        if not path.startswith("<UNWRAPPED>"):
            rows_by_path.setdefault(path, []).append((line_no, method_cell, section))
    offending = sorted(
        (m, p, tail)
        for _, method_cell, p, _, tail in rows
        for m in method_cell.split("/")
        if (m, p) in unknown
    )
    offend_fail = [t for t in offending if EXEMPT_MARKER not in t[2]]
    exempt = {(m, p) for (m, p, tail) in offending if EXEMPT_MARKER in tail}

    bad_rows: list[str] = []
    dup_keys: set[tuple[str, str]] = set()
    seen: set[tuple[str, str]] = set()
    for line_no, method_cell, path, section, _ in rows:
        if path.startswith("<UNWRAPPED>"):
            bad_rows.append(
                f"  api.md:{line_no}  [{section}]  path cell lacks backticks: {path[len('<UNWRAPPED>'):]}"
            )
            dup_keys.add((method_cell, path))
            continue
        if FOLD_RE.search(path):
            bad_rows.append(
                f"  api.md:{line_no}  [{section}]  fold row ({method_cell} {path}) — expand to the full path"
            )
        for m in method_cell.split("/") if not path.startswith("<UNWRAPPED>") else []:
            key = (m, path)
            if key in seen:
                dup_keys.add(key)
            seen.add(key)

    return {
        "rows": rows,
        "docset": docset,
        "missing": missing,
        "offending": offending,
        "offend_fail": offend_fail,
        "exempt": exempt,
        "bad_rows": bad_rows,
        "dup_keys": dup_keys,
        "rows_by_path": rows_by_path,
        "code_count": len(code),
        "doc_count": len(docset),
    }


def render_gate(res: dict[str, Any]) -> int:
    """Print the drift report; identical wording/order to the former main()."""
    rc = 0
    missing = res["missing"]
    offending = res["offending"]
    offend_fail = res["offend_fail"]
    exempt = res["exempt"]
    bad_rows = res["bad_rows"]
    dup_keys = res["dup_keys"]
    code = res["code"]

    if missing:
        rc = 1
        print(f"MISSING IN DOC — registered route not documented ({len(missing)}):")
        for method, path in missing:
            ops = ",".join(code[(method, path)]["ops"])
            print(f"  {method:7} {path}  ({ops})")

    if offend_fail:
        rc = 1
        print(f"UNKNOWN IN DOC — documented row not in app.openapi() ({len(offend_fail)}):")
        printed: set[str] = set()
        for _m, path, _tail in offend_fail:
            if path in printed:
                continue
            printed.add(path)
            for line_no, method_cell, section in res["rows_by_path"].get(path, []):
                print(f"  api.md:{line_no}  [{section}]  {method_cell} {path}")
    if exempt:
        print(f"SKIPPED (marked '{EXEMPT_MARKER}'): {len(exempt)} doc rows.")

    if bad_rows:
        rc = 1
        print(f"BROKEN / FOLD ROWS ({len(bad_rows)}):")
        for msg in sorted(bad_rows):
            print(msg)
    if dup_keys:
        rc = 1
        print(f"DUPLICATE ROWS ({len(dup_keys)}):")
        for line_no, method_cell, path, section, _ in res["rows"]:
            for m in method_cell.split("/") if not path.startswith("<UNWRAPPED>") else []:
                if (m, path) in dup_keys:
                    print(f"  api.md:{line_no}  [{section}]  {m} {path}")
                    break

    if rc:
        print(
            f"\nDrift detected: {res['code_count']} code routes vs {res['doc_count']} doc rows "
            f"({len(missing)} missing / {len(offending)} unknown)."
        )
        return rc

    print(
        f"OK: {res['doc_count']} documented endpoint rows cover "
        f"{res['code_count']} code routes ({len(exempt)} marked outside the schema)."
    )
    return 0


# ---------------------------------------------------------------------------
# --fix: append missing route rows (remediation only, never rewrites)
# ---------------------------------------------------------------------------


def sections(lines: Sequence[str]) -> list[dict[str, Any]]:
    """Endpoint sections parsed from `## <Title> — <prefix>` headings."""
    headings: list[tuple[int, re.Match[str]]] = []
    for idx, line in enumerate(lines):
        match = HEADING_RE.match(line)
        if match:
            headings.append((idx, match))

    result: list[dict[str, Any]] = []
    for pos, (heading_idx, match) in enumerate(headings):
        title = match.group(1).strip()
        prefix = None
        if HEADING_SEPARATOR in title:
            _label, _sep, tail = title.rpartition(HEADING_SEPARATOR)
            prefix = tail.strip().strip("`").strip()
        next_idx = headings[pos + 1][0] if pos + 1 < len(headings) else len(lines)

        header_cells: list[str] | None = None
        auth_col: int | None = None
        last_row_idx: int | None = None
        auth_counts: Counter[str] = Counter()
        for j in range(heading_idx + 1, next_idx):
            line = lines[j]
            if "|" not in line or line.strip().startswith("|-"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if header_cells is None and cells and cells[0] == "Method":
                header_cells = cells
                auth_col = cells.index("Auth") if "Auth" in cells else None
                continue
            if len(cells) < 2 or not METHOD_CELL_RE.match(cells[0]):
                continue
            last_row_idx = j
            if auth_col is not None and len(cells) > auth_col:
                auth_counts[cells[auth_col]] += 1

        dominant_auth = (
            sorted(auth_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            if auth_counts and auth_col is not None
            else None
        )
        result.append(
            {
                "title": title,
                "heading_idx": heading_idx,
                "prefix": prefix,
                "header_cells": header_cells,
                "auth_col": auth_col,
                "last_row_idx": last_row_idx,
                "dominant_auth": dominant_auth,
            }
        )
    return result


def _match_section(path: str, secs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Longest-prefix section match; `root` sections own the non-/relay paths."""
    if path.startswith("/relay/"):
        pool = [s for s in secs if s["prefix"] and s["prefix"] != "root"]
    else:
        pool = [s for s in secs if s["prefix"] == "root"]
    best: dict[str, Any] | None = None
    for sec in pool:
        if path.startswith(sec["prefix"]):
            if best is None or len(sec["prefix"]) > len(best["prefix"]):
                best = sec
    return best


def _new_section_meta(path: str) -> tuple[str, str]:
    """(prefix, label) for a generated section — the route minus its leaf."""
    prefix = path.rsplit("/", 1)[0]
    parts = [p for p in prefix.split("/") if p]
    label = parts[-1].replace("-", " ").title() if parts else "Other"
    return prefix, label


def _new_section_point(secs: list[dict[str, Any]], line_count: int) -> int:
    """Line idx a generated section goes before: the first unprefixed heading
    after the last prefixed one (trailing reference sections), else EOF."""
    prefixed = [s for s in secs if s["prefix"]]
    if not prefixed:
        return line_count
    last_pref = max(prefixed, key=lambda s: s["heading_idx"])
    trailing = [
        s["heading_idx"]
        for s in secs
        if s["heading_idx"] > last_pref["heading_idx"] and not s["prefix"]
    ]
    return min(trailing) if trailing else line_count


def _row(method: str, path: str, cells_before: list[str], purpose: str) -> str:
    cells = [method, f"`{path}`", *cells_before, purpose.replace("|", r"\|")]
    return "| " + " | ".join(cells) + " |"


def apply_fix(
    code: dict[tuple[str, str], dict[str, Any]], res: dict[str, Any]
) -> tuple[str, int]:
    """Return (doc text with MISSING routes inserted, row count)."""
    lines = res["lines"]
    secs = sections(lines)
    inserted = 0

    ins: list[tuple[int, list[str]]] = []  # (line pos, block inserted *at* pos)

    per_section: dict[tuple[int, int], tuple[dict[str, Any], list[tuple[str, str]]]] = {}
    new_sections: dict[tuple[str, str], list[tuple[str, str]]] = {}

    for method, path in res["missing"]:
        sec = _match_section(path, secs)
        if sec is None:
            new_sections.setdefault(_new_section_meta(path), []).append(
                (method, path)
            )
            continue
        pos = (
            sec["last_row_idx"]
            if sec["last_row_idx"] is not None
            else sec["heading_idx"]
        )
        key = (sec["heading_idx"], pos)
        if key not in per_section:
            per_section[key] = (sec, [])
        per_section[key][1].append((method, path))

    for (heading_idx, pos), (sec, items) in per_section.items():
        rows = []
        if sec["last_row_idx"] is None:
            # matched section without a table yet: build one after the heading
            header = sec["header_cells"] or ["Method", "Path", "Auth", "Purpose"]
            cells_before = [NEW_SECTION_AUTH] if "Auth" in header else []
            rows.append("")
            rows.append("| " + " | ".join(header) + " |")
            rows.append("|" + "|".join(["---"] * len(header)) + "|")
            block_pos = heading_idx + 1
        else:
            auth = (
                sec["dominant_auth"]
                if sec["auth_col"] is not None and sec["dominant_auth"]
                else None
            )
            cells_before = [auth] if auth is not None else []
            block_pos = pos + 1
        for method, path in sorted(items, key=lambda it: (it[1], it[0])):
            rows.append(
                _row(
                    method,
                    path,
                    cells_before,
                    code[(method, path)]["summary"] or "(undocumented)",
                )
            )
        inserted += len(rows)
        ins.append((block_pos, rows))

    if new_sections:
        point = _new_section_point(secs, len(lines))
        for (prefix, label), items in sorted(new_sections.items()):
            rows = [
                _row(
                    method,
                    path,
                    [NEW_SECTION_AUTH],
                    code[(method, path)]["summary"] or "(undocumented)",
                )
                for method, path in sorted(items, key=lambda it: (it[1], it[0]))
            ]
            block = [
                f"## {label} — `{prefix}`",
                "",
                "| Method | Path | Auth | Purpose |",
                "|---|---|---|---|",
                *rows,
                "",
            ]
            if point == len(lines) or (point > 0 and lines[point - 1].strip()):
                # keep the one-blank-line spacing of the original headings
                block.insert(0, "")
            inserted += len(rows)
            ins.append((point, block))
            point += len(block)

    for pos, block in sorted(ins, key=lambda t: -t[0]):
        lines[pos:pos] = block

    return "\n".join(lines) + "\n", inserted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--server",
        required=True,
        help="path to an iowap-server checkout (docs CI: ./iowap-server)",
    )
    parser.add_argument(
        "--doc", default="reference/api.md", help="api reference markdown"
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="sync mode: insert missing route rows and rewrite the doc",
    )
    args = parser.parse_args()

    code = openapi_routes(Path(args.server))

    if args.fix:
        doc_path = Path(args.doc)
        original = doc_path.read_text(encoding="utf-8")
        res0 = dict(evaluate(code, original.splitlines()), lines=original.splitlines())
        if not res0["missing"]:
            print(
                "SYNC: no MISSING routes — --fix only inserts rows; any other "
                "drift is report-only (run the gate without --fix)."
            )
            return (
                1
                if (res0["offend_fail"] or res0["bad_rows"] or res0["dup_keys"])
                else 0
            )
        new_text, inserted = apply_fix(code, res0)
        doc_path.write_text(new_text, encoding="utf-8")
        print(f"SYNC: inserted {inserted} endpoint row(s) into {args.doc}:")
        for method, path in res0["missing"]:
            print(f"  + {method:7} {path}")
        res = dict(evaluate(code, new_text.splitlines()), code=code)
        rc = render_gate(res)
        if rc:
            print("SYNC: gate still red after fix (report above).")
        return rc

    res = dict(
        evaluate(code, Path(args.doc).read_text(encoding="utf-8").splitlines()),
        code=code,
    )
    return render_gate(res)


if __name__ == "__main__":
    sys.exit(main())
