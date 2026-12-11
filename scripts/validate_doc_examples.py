#!/usr/bin/env python3
"""Validate the spec's own payload examples against the canonical JSON Schema.

Extracts fenced ```json blocks from markdown files, picks out the ones that
look like Location Protocol payloads, and validates each against
json-schema/schema.json with the Draft 07 validator. Exits 1 on any failure,
or if no payloads were found at all (the extractor is then broken).

A block counts as a payload when it parses as a JSON object containing
``lp_version`` or ``location_type``. Blocks that do not parse as JSON are
skipped, which covers prose fragments and the deliberately invalid examples
(those carry a ``// Invalid:`` comment inside the block).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable, List, Tuple

from jsonschema import Draft7Validator

REPO_ROOT = Path(__file__).resolve().parents[1]
PAYLOAD_KEYS = ("lp_version", "location_type")


def iter_json_blocks(path: Path) -> Iterable[Tuple[int, str]]:
    """Yield (first line number, text) for each ```json fenced block.

    Same line-scanning approach as parse_markdown_json_blocks in
    verify_json_schema.py; fences may be indented (e.g. inside admonitions).
    """
    in_block = False
    start = 0
    lines: List[str] = []
    for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if not in_block and stripped.lower().startswith("```json"):
            in_block, start, lines = True, idx + 1, []
        elif in_block and stripped.startswith("```"):
            in_block = False
            yield start, "\n".join(lines)
        elif in_block:
            lines.append(line)


def iter_markdown_files(paths: Iterable[Path]) -> Iterable[Path]:
    for path in paths:
        if path.is_dir():
            yield from sorted(path.rglob("*.md"))
        elif path.is_file() and path.suffix == ".md":
            yield path
        else:
            print(f"Skipping {path}: not a markdown file or directory.")


def resolve_default_paths() -> List[Path]:
    return [REPO_ROOT / "README.md", REPO_ROOT / "docs" / "spec-page"]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate documentation payload examples against the canonical schema.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Markdown files or directories (default: README.md and docs/spec-page/).",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=REPO_ROOT / "json-schema" / "schema.json",
        help="Canonical payload schema (default: json-schema/schema.json).",
    )
    args = parser.parse_args()

    validator = Draft7Validator(json.loads(args.schema.read_text(encoding="utf-8")))

    checked = 0
    failures: List[str] = []
    for md_path in iter_markdown_files(args.paths or resolve_default_paths()):
        for line, text in iter_json_blocks(md_path):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            if not isinstance(data, dict) or not any(k in data for k in PAYLOAD_KEYS):
                continue
            checked += 1
            error = next(iter(sorted(validator.iter_errors(data), key=str)), None)
            if error is not None:
                try:
                    shown = md_path.relative_to(REPO_ROOT)
                except ValueError:
                    shown = md_path
                where = "/".join(str(p) for p in error.absolute_path) or "(root)"
                failures.append(f"{shown}:{line}: {where}: {error.message}")

    if checked == 0:
        print("No payload examples found; the extractor is likely broken.")
        return 1
    for failure in failures:
        print(f"FAIL {failure}")
    print(f"{checked} payload(s) checked, {len(failures)} failure(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
