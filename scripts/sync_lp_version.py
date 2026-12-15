#!/usr/bin/env python3
"""Keep every lp_version example in step with the VERSION file.

VERSION at the repository root is the single source of truth for the spec's
version, and payloads written for this version of the spec carry the same
value in ``lp_version``. This script writes that value everywhere the repo
shows an example payload:

  - ``lp_version`` values in payload examples in README.md and
    docs/spec-page/ (JSON, TypeScript and Python forms, and the EAS
    ``SchemaEncoder`` row), plus "e.g." mentions on lines about lp_version;
  - the ``examples`` of the lp_version definition in json-schema/schema.json,
    and the schema's ``$id``, which names the release tag ``v<VERSION>`` so
    that each released schema identifies itself by its version.

Only values that look like a version (start with a digit) are rewritten, so
deliberately invalid examples such as ``"lp_version": "v1"`` are left alone.

Usage:
    python scripts/sync_lp_version.py          # rewrite files in place
    python scripts/sync_lp_version.py --check  # exit 1 if any file is stale
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Callable, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = REPO_ROOT / "VERSION"
SCHEMA = REPO_ROOT / "json-schema" / "schema.json"

# A version-like value: starts with a digit, then anything up to the quote.
VALUE = r'[0-9][^"\'\s]*'

# "lp_version": "x" (JSON, Python) and lp_version: "x" (TypeScript).
KEY_VALUE_RE = re.compile(r'((?:"lp_version"|\blp_version)\s*:\s*)"(' + VALUE + r')"')
# { name: "lp_version", value: "x", ... } in the EAS appendix.
EAS_ROW_RE = re.compile(r'(name:\s*"lp_version",\s*value:\s*)"(' + VALUE + r')"')
# "(e.g., "x")" style mentions, only on lines that talk about lp_version or
# the specification version.
EG_RE = re.compile(r'(e\.g\.,?\s*[`"\']*)(' + VALUE + r')([`"\']*)')
EG_LINE_RE = re.compile(r"lp_version|specification version", re.IGNORECASE)
# "examples": ["x"] inside the lp_version definition of schema.json.
SCHEMA_EXAMPLES_RE = re.compile(
    r'("lp_version":\s*\{[^{}]*?"examples":\s*\[)"(' + VALUE + r')"'
)
# The schema's "$id": the raw file at the release tag for this version.
SCHEMA_ID_URL = (
    "https://raw.githubusercontent.com/DecentralizedGeo/location-protocol-spec/"
    "refs/tags/v{version}/json-schema/schema.json"
)
SCHEMA_ID_RE = re.compile(r'("\$id":\s*)"[^"]*"')


def read_version() -> str:
    version = VERSION_FILE.read_text(encoding="utf-8").strip()
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    pattern = schema["definitions"]["lp_version"]["pattern"]
    if not re.search(pattern, version):
        raise SystemExit(
            f"VERSION {version!r} does not match the schema's lp_version pattern {pattern!r}."
        )
    return version


def rewrite_examples(text: str, version: str) -> str:
    text = KEY_VALUE_RE.sub(lambda m: f'{m.group(1)}"{version}"', text)
    text = EAS_ROW_RE.sub(lambda m: f'{m.group(1)}"{version}"', text)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if EG_LINE_RE.search(line):
            lines[i] = EG_RE.sub(lambda m: f"{m.group(1)}{version}{m.group(3)}", line)
    return "\n".join(lines)


def rewrite_schema(text: str, version: str) -> str:
    text = SCHEMA_EXAMPLES_RE.sub(lambda m: f'{m.group(1)}"{version}"', text)
    schema_id = SCHEMA_ID_URL.format(version=version)
    text, count = SCHEMA_ID_RE.subn(lambda m: f'{m.group(1)}"{schema_id}"', text, count=1)
    if count != 1:
        raise SystemExit("schema.json: no \"$id\" found.")
    return text


def expected_files(version: str) -> Dict[Path, str]:
    """Return the expected content of every file this script manages."""
    out: Dict[Path, str] = {}

    def apply(path: Path, *steps: Callable[[str], str]) -> None:
        text = out.get(path, path.read_text(encoding="utf-8"))
        for step in steps:
            text = step(text)
        out[path] = text

    for path in [REPO_ROOT / "README.md", *sorted((REPO_ROOT / "docs" / "spec-page").rglob("*.md"))]:
        apply(path, lambda t: rewrite_examples(t, version))
    apply(SCHEMA, lambda t: rewrite_schema(t, version))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync lp_version examples with the VERSION file.")
    parser.add_argument("--check", action="store_true", help="Write nothing; exit 1 if any file is stale.")
    args = parser.parse_args()

    version = read_version()
    expected = expected_files(version)
    stale: List[Path] = [
        path for path, text in expected.items()
        if path.read_text(encoding="utf-8") != text
    ]
    if args.check:
        for path in stale:
            print(f"STALE {path.relative_to(REPO_ROOT)}")
        if stale:
            print(f"{len(stale)} file(s) out of step with VERSION {version}; "
                  "run python scripts/sync_lp_version.py.")
            return 1
        print(f"All lp_version examples match VERSION {version}.")
        return 0

    for path in stale:
        path.write_text(expected[path], encoding="utf-8")
        print(f"updated {path.relative_to(REPO_ROOT)}")
    print(f"{len(stale)} file(s) updated to VERSION {version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
