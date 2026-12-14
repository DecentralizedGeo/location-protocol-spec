#!/usr/bin/env python3
"""Keep every lp_version example in step with the VERSION file.

VERSION at the repository root is the single source of truth for the spec's
version, and payloads written for this version of the spec carry the same
value in ``lp_version``. This script writes that value everywhere the repo
shows an example payload, and regenerates what depends on it:

  - ``lp_version`` values in payload examples in README.md and
    docs/spec-page/ (JSON, TypeScript and Python forms, and the EAS
    ``SchemaEncoder`` row), plus "e.g." mentions on lines about lp_version;
  - the ``examples`` of the lp_version definition in json-schema/schema.json,
    and the schema's ``$id``, which names the release tag ``v<VERSION>`` so
    that each released schema identifies itself by its version;
  - the payload in scripts/generate_encoding_example.py;
  - test-vectors/encoding.json, via scripts/generate_test_vectors.py, which
    reads VERSION itself;
  - the CBOR hex, Base64url and SHA-256 of the worked example in
    implementation/encoding.md and the encoded payloads in
    implementation/examples.md, which change with lp_version;
  - the test-vectors link in implementation/encoding.md, which names the
    release tag ``v<VERSION>`` so that each version's docs link to that
    version's vectors.

Only values that look like a version (start with a digit) are rewritten, so
deliberately invalid examples such as ``"lp_version": "v1"`` are left alone.

Usage:
    python scripts/sync_lp_version.py          # rewrite files in place
    python scripts/sync_lp_version.py --check  # exit 1 if any file is stale
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
from pathlib import Path
from typing import Callable, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = REPO_ROOT / "VERSION"
SCHEMA = REPO_ROOT / "json-schema" / "schema.json"
VECTORS = REPO_ROOT / "test-vectors" / "encoding.json"
ENCODING_DOC = REPO_ROOT / "docs" / "spec-page" / "implementation" / "encoding.md"
EXAMPLES_DOC = REPO_ROOT / "docs" / "spec-page" / "implementation" / "examples.md"
ENCODING_EXAMPLE_SCRIPT = REPO_ROOT / "scripts" / "generate_encoding_example.py"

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
# The test-vectors link in encoding.md: the directory at the release tag.
VECTORS_URL = "https://github.com/DecentralizedGeo/location-protocol-spec/tree/v{version}/test-vectors"
VECTORS_LINK_RE = re.compile(
    r"https://github\.com/DecentralizedGeo/location-protocol-spec/tree/[^/)\s]+/test-vectors"
)

# Lines quoting the worked example's encodings in encoding.md (same shapes the
# validator looks for), and the encoded payloads in examples.md.
DOC_HEX_RE = re.compile(r"^a5[0-9a-f]+$")
DOC_B64_RE = re.compile(r"^p[A-Za-z0-9_-]{30,}$")
DOC_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
EXAMPLES_B64_RE = re.compile(r'"(pGNz[A-Za-z0-9_-]+)"')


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


def load_generator():
    path = REPO_ROOT / "scripts" / "generate_test_vectors.py"
    spec = importlib.util.spec_from_file_location("generate_test_vectors", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rewrite_vectors_link(text: str, version: str) -> str:
    text, count = VECTORS_LINK_RE.subn(VECTORS_URL.format(version=version), text)
    if count != 1:
        raise SystemExit(f"encoding.md: expected exactly one test-vectors link, found {count}.")
    return text


def replace_lines(text: str, regex: re.Pattern, new: str, label: str) -> str:
    lines = text.split("\n")
    hits = [i for i, line in enumerate(lines) if regex.match(line.strip())]
    if len(hits) != 1:
        raise SystemExit(f"encoding.md: expected exactly one {label} line, found {len(hits)}.")
    i = hits[0]
    lines[i] = lines[i].replace(lines[i].strip(), new)
    return "\n".join(lines)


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
    apply(ENCODING_EXAMPLE_SCRIPT, lambda t: rewrite_examples(t, version))

    generator = load_generator()
    if generator.LP_VERSION != version:
        raise SystemExit(
            f"generate_test_vectors.py uses lp_version {generator.LP_VERSION!r}, not VERSION {version!r}."
        )
    document = generator.build_document(SCHEMA)
    out[VECTORS] = generator.render(document)

    by_id = {v["id"]: v for v in document["vectors"]}
    worked = by_id["geojson-point-worked-example"]
    apply(
        ENCODING_DOC,
        lambda t: replace_lines(t, DOC_HEX_RE, worked["cbor_hex"], "CBOR hex"),
        lambda t: replace_lines(t, DOC_B64_RE, worked["base64url"], "Base64url"),
        lambda t: replace_lines(t, DOC_SHA_RE, worked["sha256"], "SHA-256"),
        lambda t: rewrite_vectors_link(t, version),
    )
    minimal = by_id["coordinate-decimal-minimal"]["base64url"]
    apply(EXAMPLES_DOC, lambda t: EXAMPLES_B64_RE.sub(f'"{minimal}"', t))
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
