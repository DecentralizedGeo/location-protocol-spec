#!/usr/bin/env python3
"""Independently check the golden encoding vectors in test-vectors/encoding.json.

This checker does not share code with scripts/generate_test_vectors.py. For
every vector it verifies that:

  a. the payload validates against json-schema/schema.json (Draft 07);
  b. decoding ``cbor_hex`` yields exactly the payload;
  c. re-encoding the payload with deterministic CBOR, after applying the
     whole-number rule, yields ``cbor_hex``, and the CBOR holds no float
     that the rule says must be an integer;
  d. ``base64url`` is the unpadded Base64url of the CBOR bytes;
  e. ``sha256`` is the SHA-256 of the CBOR bytes (not of the Base64url text);
  f. ``canonical_json`` is the RFC 8785 (JCS) rendering of the payload,
     computed here by a separate implementation that is itself checked
     against known ECMAScript outputs (JCS_NUMBER_CASES);
  g. ids are unique and kebab-case.

It also cross-checks the documentation: the worked example in
docs/spec-page/implementation/encoding.md must equal the vector
``geojson-point-worked-example``, and the encoded payload embedded in
docs/spec-page/implementation/examples.md must equal the vector
``coordinate-decimal-minimal``.

It also runs a small set of must-reject payloads through the schema, which
locks in the H3, geohash, srs and lp_version patterns and the shape of a
coordinate-decimal+lat-lon value: each is a valid control payload with one
field broken, and the control itself must still validate. For srs it also
checks a list of identifiers that must stay valid, so the pattern cannot be
tightened to OGC identifiers only without failing here.

Prints one line per failure (``<vector id>: <what failed>``) and a summary.
Exits 1 on any failure, or if the file holds no vectors; otherwise 0.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import re
import struct
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List

import cbor2
from jsonschema import Draft7Validator

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VECTORS = REPO_ROOT / "test-vectors" / "encoding.json"
ENCODING_DOC = REPO_ROOT / "docs" / "spec-page" / "implementation" / "encoding.md"
EXAMPLES_DOC = REPO_ROOT / "docs" / "spec-page" / "implementation" / "examples.md"

KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
REQUIRED_FIELDS = ("id", "payload", "canonical_json", "cbor_hex", "base64url", "sha256")

# Lone-line patterns in encoding.md's worked example (each in its own code fence).
DOC_HEX_RE = re.compile(r"^a5[0-9a-f]+$")
DOC_B64_RE = re.compile(r"^p[A-Za-z0-9_-]{30,}$")
DOC_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
# Encoded payloads quoted in examples.md.
EXAMPLES_B64_RE = re.compile(r'"(pGNz[A-Za-z0-9_-]+)"')


# Known RFC 8785 / ECMAScript Number::toString outputs, as IEEE 754 bit
# patterns, taken from Node.js String(x). They pin the number rules that a
# general-purpose JSON library gets wrong (exponent form, -0, integral values).
JCS_NUMBER_CASES = [
    ("0000000000000000", "0"),
    ("8000000000000000", "0"),
    ("0000000000000001", "5e-324"),
    ("8000000000000001", "-5e-324"),
    ("7fefffffffffffff", "1.7976931348623157e+308"),
    ("4340000000000000", "9007199254740992"),
    ("444b1ae4d6e2ef50", "1e+21"),
    ("44b52d02c7e14af6", "1e+23"),
    ("3eb0c6f7a0b5ed8d", "0.000001"),
    ("3e7ad7f29abcaf48", "1e-7"),
    ("4046800000000000", "45"),
    ("c05280624dd2f1aa", "-74.006"),
    ("41b3de4355555553", "333333333.3333332"),
    ("3e70000000000000", "5.960464477539063e-8"),
]
JCS_KEY_ORDER_CASE = ({"\u20ac": 1, "\r": 2, "\ufb33": 3, "1": 4, "\U0001f600": 5, "\u0080": 6, "\u00f6": 7},
                      ["\r", "1", "\u0080", "\u00f6", "\u20ac", "\U0001f600", "\ufb33"])


def jcs_format_number(x: float) -> str:
    """ECMAScript Number::toString, found by searching for the shortest
    round-tripping precision rather than by parsing repr()."""
    if x != x or x in (float("inf"), float("-inf")):
        raise ValueError("NaN and Infinity have no JSON form")
    if x == 0.0:
        return "0"
    sign = "-" if x < 0 else ""
    x = abs(x)
    exact = Decimal(x)
    for precision in range(1, 18):
        # The correctly rounded string may not round-trip at a precision where
        # a neighbour one unit away in the last digit does, so try those too
        # and keep the round-tripping candidate closest to x.
        rounded = Decimal(f"{x:.{precision - 1}e}")
        unit = Decimal(1).scaleb(rounded.adjusted() - (precision - 1))
        candidates = [c for c in (rounded, rounded - unit, rounded + unit)
                      if c > 0 and len(c.as_tuple().digits) <= precision and float(c) == x]
        if candidates:
            best = min(candidates, key=lambda c: abs(c - exact))
            break
    sign_, digit_tuple, exponent_ = best.normalize().as_tuple()
    digits = "".join(map(str, digit_tuple))
    n = exponent_ + len(digits)
    k = len(digits)
    if k <= n <= 21:
        return sign + digits + "0" * (n - k)
    if 0 < n <= 21:
        return sign + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return sign + "0." + "0" * -n + digits
    exp = n - 1
    mantissa = digits if k == 1 else digits[0] + "." + digits[1:]
    return f"{sign}{mantissa}e{'+' if exp > 0 else '-'}{abs(exp)}"


def jcs_escape(s: str) -> str:
    out = ['"']
    for ch in s:
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            raise ValueError("lone surrogate")
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif cp < 0x20:
            short = {0x08: "\\b", 0x09: "\\t", 0x0A: "\\n", 0x0C: "\\f", 0x0D: "\\r"}
            out.append(short.get(cp, f"\\u{cp:04x}"))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def utf16_units(s: str) -> List[int]:
    units: List[int] = []
    for ch in s:
        cp = ord(ch)
        if cp > 0xFFFF:
            cp -= 0x10000
            units += [0xD800 + (cp >> 10), 0xDC00 + (cp & 0x3FF)]
        else:
            units.append(cp)
    return units


def jcs(value: Any) -> str:
    """RFC 8785 canonical JSON."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        if isinstance(value, int) and abs(value) > 2**53 - 1 and int(float(value)) != value:
            raise ValueError("integer with no exact float form")
        return jcs_format_number(float(value))
    if isinstance(value, str):
        return jcs_escape(value)
    if isinstance(value, list):
        return "[" + ",".join(jcs(v) for v in value) + "]"
    if isinstance(value, dict):
        members = sorted(value.items(), key=lambda item: utf16_units(item[0]))
        return "{" + ",".join(jcs_escape(k) + ":" + jcs(v) for k, v in members) + "}"
    raise TypeError(type(value).__name__)


def check_jcs_self_test() -> List[str]:
    """Check the JCS implementation above against known outputs."""
    failures: List[str] = []
    for bits, expected in JCS_NUMBER_CASES:
        x = struct.unpack(">d", bytes.fromhex(bits))[0]
        got = jcs_format_number(x)
        if got != expected:
            failures.append(f"jcs self-test: {bits} gives {got!r}, expected {expected!r}")
    members, order = JCS_KEY_ORDER_CASE
    expected = "{" + ",".join(jcs_escape(k) + ":" + str(members[k]) for k in order) + "}"
    if jcs(members) != expected:
        failures.append("jcs self-test: member order is not by UTF-16 code units")
    if jcs("\u0007\n\"\\\u007f/") != '"\\u0007\\n\\"\\\\\u007f/"':
        failures.append("jcs self-test: string escaping differs from RFC 8785 section 3.2.2.2")
    return failures


def b64url_nopad(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


SAFE_LIMIT = 9007199254740991  # 2**53 - 1


def must_be_integer(x: float) -> bool:
    """True if the whole-number rule requires this float to be a CBOR integer."""
    return math.isfinite(x) and math.floor(x) == x and -SAFE_LIMIT <= x <= SAFE_LIMIT


def with_integers(value: Any) -> Any:
    """The payload with the whole-number rule applied (45.0 -> 45, -0.0 -> 0)."""
    if isinstance(value, list):
        return [with_integers(v) for v in value]
    if isinstance(value, dict):
        return {k: with_integers(v) for k, v in value.items()}
    if type(value) is float and must_be_integer(value):
        return int(math.floor(value))
    if type(value) is int and abs(value) > SAFE_LIMIT:
        if int(float(value)) != value:
            raise ValueError(f"integer {value} has no exact float form")
        return float(value)
    return value


def floats_that_must_be_integers(decoded: Any, path: str = "") -> List[str]:
    """Paths in decoded CBOR where a float breaks the whole-number rule."""
    found: List[str] = []
    stack = [(path or "<root>", decoded)]
    while stack:
        where, item = stack.pop()
        if type(item) is float and must_be_integer(item):
            found.append(where)
        elif type(item) is int and abs(item) > SAFE_LIMIT:
            found.append(where + " (an integer above 2^53 - 1, which must be a float)")
        elif isinstance(item, dict):
            stack.extend((f"{where}/{k}", v) for k, v in item.items())
        elif isinstance(item, list):
            stack.extend((f"{where}[{i}]", v) for i, v in enumerate(item))
    return sorted(found)


CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"

# (id, location_type, location, valid control for the same type). The control
# proves the case is rejected for the intended reason.
MUST_REJECT = [
    ("h3-prefix-9", "h3", "9928308280fffff", "8928308280fffff"),
    ("h3-prefix-a", "h3", "a928308280fffff", "8928308280fffff"),
    ("h3-prefix-b", "h3", "b928308280fffff", "8928308280fffff"),
    ("h3-too-short", "h3", "8928308280ffff", "8928308280fffff"),
    ("h3-too-long", "h3", "8928308280ffffff", "8928308280fffff"),
    ("h3-uppercase", "h3", "8928308280FFFFF", "8928308280fffff"),
    ("h3-empty", "h3", "", "8928308280fffff"),
    ("h3-trailing-newline", "h3", "8928308280fffff\n", "8928308280fffff"),
    ("geohash-14-chars", "geohash", "9q8yyk8ytpxrbb", "9q8yyk8ytpxrb"),
    ("geohash-empty", "geohash", "", "9q8yyk8ytpxrb"),
    ("geohash-invalid-char-a", "geohash", "9q8yyk8ytpxa", "9q8yyk8ytpxr"),
    ("geohash-uppercase", "geohash", "9Q8YYK8YTPXR", "9q8yyk8ytpxr"),
    ("geohash-trailing-newline", "geohash", "9q8yyk8ytpxr\n", "9q8yyk8ytpxr"),
    ("lat-lon-text-pair", "coordinate-decimal+lat-lon", "40.7128, -74.006", [40.7128, -74.006]),
    ("lat-lon-three-numbers", "coordinate-decimal+lat-lon", [40.7128, -74.006, 10.5], [40.7128, -74.006]),
    ("lat-lon-string-numbers", "coordinate-decimal+lat-lon", ["40.7128", "-74.006"], [40.7128, -74.006]),
]


# (id, srs). Each replaces the srs of a valid control payload. The schema
# accepts an HTTP(S) URI or a URN and nothing else.
SRS_MUST_REJECT = [
    ("srs-shorthand-epsg", "EPSG:4326"),
    ("srs-shorthand-crs84", "CRS:84"),
    ("srs-bare-word", "banana"),
    ("srs-empty", ""),
    ("srs-http-no-host", "http://"),
    ("srs-other-scheme", "ftp://example.org/def/crs/local/1/grid"),
    ("srs-urn-no-nss", "urn:ogc"),
    ("srs-urn-one-char-nid", "urn:x:crs"),
    ("srs-inner-space", "http://www.opengis.net/def/crs/OGC/1.3/ CRS84"),
    ("srs-trailing-space", CRS84 + " "),
    # Python's `$` matches before a final newline, so the schema's patterns
    # end with `(?![\s\S])` instead; the trailing-newline cases here and in
    # the other lists fail if one goes back to `$`.
    ("srs-trailing-newline", CRS84 + "\n"),
    ("srs-urn-trailing-newline", "urn:ogc:def:crs:OGC:1.3:CRS84\n"),
    ("srs-uppercase-http", "HTTP://www.opengis.net/def/crs/OGC/1.3/CRS84"),
    ("srs-uppercase-urn", "URN:ogc:def:crs:OGC:1.3:CRS84"),
]

# (id, srs). Identifiers the schema must keep accepting: both OGC forms, and an
# identifier from a registry other than OGC's.
SRS_MUST_ACCEPT = [
    ("srs-ogc-http", CRS84),
    ("srs-ogc-https", "https://www.opengis.net/def/crs/EPSG/0/4326"),
    ("srs-ogc-urn", "urn:ogc:def:crs:OGC:1.3:CRS84"),
    ("srs-ogc-urn-empty-version", "urn:ogc:def:crs:EPSG::4326"),
    ("srs-other-registry", "https://example.org/def/crs/local/1/grid"),
]


# (id, lp_version). Each replaces the lp_version of a valid control payload.
# lp_version is a SemVer 2.0.0 version with an optional pre-release suffix and
# no build metadata.
LP_VERSION_MUST_REJECT = [
    ("lp-version-two-parts", "1.0"),
    ("lp-version-v-prefix", "v1.0.0"),
    ("lp-version-empty", ""),
    ("lp-version-trailing-newline", "1.0.0\n"),
    ("lp-version-leading-zero", "01.0.0"),
    ("lp-version-empty-prerelease", "1.0.0-"),
    ("lp-version-empty-prerelease-identifier", "1.0.0-rc..1"),
    ("lp-version-prerelease-leading-zero", "1.0.0-01"),
    ("lp-version-prerelease-invalid-char", "1.0.0-rc_1"),
    ("lp-version-build-metadata", "1.0.0+build.1"),
    ("lp-version-prerelease-trailing-newline", "1.0.0-rc.1\n"),
    # Python's \d also matches non-ASCII digits, so the pattern uses [0-9].
    ("lp-version-arabic-indic-digits", "\u0661.\u0660.\u0660"),
]

# (id, lp_version). Values the schema must keep accepting.
LP_VERSION_MUST_ACCEPT = [
    ("lp-version-release", "1.0.0"),
    ("lp-version-zero-major", "0.3.0"),
    ("lp-version-multi-digit", "10.20.30"),
    ("lp-version-rc", "0.3.0-rc.1"),
    ("lp-version-alpha", "1.0.0-alpha"),
    ("lp-version-numeric-prerelease", "1.0.0-0.3.7"),
    ("lp-version-hyphenated-prerelease", "1.0.0-x-y-z.--"),
    ("lp-version-alphanumeric-leading-zero", "1.0.0-0a"),
]


# (id, location_type, location). A custom location type is named
# <namespace>.<type>.v<major>; the schema accepts any location value for it.
LOCATION_TYPE_MUST_ACCEPT = [
    ("custom-type-string", "community.what3words.v1", "///filled.count.soap"),
    ("custom-type-object", "acme.grid-cell.v2", {"row": 4, "col": 7}),
    ("custom-type-plus", "acme.coordinate-ddm+lat-lon.v1", ["4458.03N", "10346.29W"]),
    ("registered-type-unchanged", "h3", "8928308280fffff"),
]

# (id, location_type). Each must be rejected whatever the location value.
LOCATION_TYPE_MUST_REJECT = [
    ("custom-type-no-version", "community.what3words"),
    ("custom-type-no-namespace", "what3words.v1"),
    ("custom-type-uppercase", "community.What3words.v1"),
    ("custom-type-version-leading-zero", "community.what3words.v01"),
    ("custom-type-empty-segment", "community..v1"),
    ("custom-type-trailing-newline", "community.what3words.v1\n"),
    ("unregistered-bare-name", "what3words"),
]


def check_location_type(validator: Draft7Validator) -> List[str]:
    base = {"lp_version": "0.3.0", "srs": CRS84}
    failures: List[str] = []
    for case_id, location_type, location in LOCATION_TYPE_MUST_ACCEPT:
        if not validator.is_valid({**base, "location_type": location_type, "location": location}):
            failures.append(f"must-accept {case_id}: {location_type!r} no longer validates")
    for case_id, location_type in LOCATION_TYPE_MUST_REJECT:
        if validator.is_valid({**base, "location_type": location_type, "location": "x"}):
            failures.append(f"must-reject {case_id}: {location_type!r} validates but should be rejected")
    return failures


def check_lp_version(validator: Draft7Validator) -> List[str]:
    base = {"srs": CRS84, "location_type": "h3", "location": "8928308280fffff"}
    failures: List[str] = []
    for case_id, version in LP_VERSION_MUST_ACCEPT:
        if not validator.is_valid({**base, "lp_version": version}):
            failures.append(f"must-accept {case_id}: {version!r} no longer validates")
    for case_id, version in LP_VERSION_MUST_REJECT:
        if validator.is_valid({**base, "lp_version": version}):
            failures.append(f"must-reject {case_id}: {version!r} validates but should be rejected")
    return failures


def check_srs(validator: Draft7Validator) -> List[str]:
    base = {"lp_version": "1.0.0", "location_type": "h3", "location": "8928308280fffff"}
    failures: List[str] = []
    for case_id, srs in SRS_MUST_ACCEPT:
        if not validator.is_valid({**base, "srs": srs}):
            failures.append(f"must-accept {case_id}: {srs!r} no longer validates")
    for case_id, srs in SRS_MUST_REJECT:
        if validator.is_valid({**base, "srs": srs}):
            failures.append(f"must-reject {case_id}: {srs!r} validates but should be rejected")
    return failures


def check_must_reject(validator: Draft7Validator) -> List[str]:
    failures: List[str] = []
    for case_id, location_type, location, control in MUST_REJECT:
        base = {"lp_version": "1.0.0", "srs": CRS84, "location_type": location_type}
        if not validator.is_valid({**base, "location": control}):
            failures.append(f"must-reject {case_id}: valid control {control!r} no longer validates")
        if validator.is_valid({**base, "location": location}):
            failures.append(f"must-reject {case_id}: {location!r} validates but should be rejected")
    return failures


def check_vector(vec: Dict[str, Any], validator: Draft7Validator) -> List[str]:
    """Return a list of failure descriptions for one vector."""
    missing = [f for f in REQUIRED_FIELDS if f not in vec]
    if missing:
        return [f"missing field(s): {', '.join(missing)}"]

    failures: List[str] = []
    payload = vec["payload"]

    # (a) schema
    for err in sorted(validator.iter_errors(payload), key=lambda e: list(e.absolute_path)):
        loc = "/".join(str(p) for p in err.absolute_path) or "<root>"
        failures.append(f"payload fails schema at {loc}: {err.message}")

    # (b) decode matches payload, (c) re-encode matches bytes
    try:
        cbor_bytes = bytes.fromhex(vec["cbor_hex"])
    except ValueError:
        failures.append("cbor_hex is not valid hex")
        return failures
    try:
        decoded = cbor2.loads(cbor_bytes)
    except Exception as exc:  # cbor2 raises several error types on bad input
        failures.append(f"cbor_hex does not decode: {exc}")
    else:
        if decoded != payload:  # compares numbers by value, so 45 == 45.0
            failures.append("cbor_hex does not decode to payload")
        for where in floats_that_must_be_integers(decoded):
            failures.append(f"cbor_hex breaks the whole-number rule at {where}")
    if cbor2.dumps(with_integers(payload), canonical=True) != cbor_bytes:
        failures.append("deterministic re-encoding of payload differs from cbor_hex")

    # (d) base64url
    if vec["base64url"] != b64url_nopad(cbor_bytes):
        failures.append("base64url is not the unpadded Base64url of cbor_hex")

    # (e) hash over CBOR bytes
    if vec["sha256"] != hashlib.sha256(cbor_bytes).hexdigest():
        failures.append("sha256 is not the SHA-256 of the CBOR bytes")

    # (f) canonical JSON
    try:
        expected_json = jcs(payload)
    except (ValueError, TypeError) as exc:
        failures.append(f"payload has no RFC 8785 form: {exc}")
    else:
        if vec["canonical_json"] != expected_json:
            failures.append("canonical_json is not the RFC 8785 (JCS) rendering of payload")

    return failures


def check_docs(by_id: Dict[str, Dict[str, Any]]) -> List[str]:
    """Cross-check the worked examples in the docs against their vectors."""
    failures: List[str] = []

    # encoding.md worked example
    wid = "geojson-point-worked-example"
    vec = by_id.get(wid)
    if vec is None:
        failures.append(f"{wid}: vector not found (needed for encoding.md cross-check)")
    else:
        lines = [ln.strip() for ln in ENCODING_DOC.read_text(encoding="utf-8").splitlines()]
        for label, regex, field in (
            ("CBOR hex", DOC_HEX_RE, "cbor_hex"),
            ("Base64url", DOC_B64_RE, "base64url"),
            ("SHA-256", DOC_SHA_RE, "sha256"),
        ):
            found = [ln for ln in lines if regex.match(ln)]
            if len(found) != 1:
                failures.append(
                    f"{wid}: expected exactly one {label} line in encoding.md, found {len(found)}"
                )
            elif found[0] != vec.get(field):
                failures.append(f"{wid}: encoding.md {label} differs from vector {field}")

    # examples.md embedded payload
    eid = "coordinate-decimal-minimal"
    vec = by_id.get(eid)
    if vec is None:
        failures.append(f"{eid}: vector not found (needed for examples.md cross-check)")
    else:
        found = EXAMPLES_B64_RE.findall(EXAMPLES_DOC.read_text(encoding="utf-8"))
        if not found:
            failures.append(f"{eid}: no encoded payload found in examples.md")
        for value in found:
            if value != vec.get("base64url"):
                failures.append(f"{eid}: examples.md encoded payload differs from vector base64url")
                break

    return failures


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check golden encoding test vectors against independent CBOR/Base64url/SHA-256 computations.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=DEFAULT_VECTORS,
        help="Vectors file (default: test-vectors/encoding.json).",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=REPO_ROOT / "json-schema" / "schema.json",
        help="Canonical payload schema (default: json-schema/schema.json).",
    )
    args = parser.parse_args()

    validator = Draft7Validator(json.loads(args.schema.read_text(encoding="utf-8")))
    data = json.loads(args.path.read_text(encoding="utf-8"))
    vectors = data.get("vectors", [])

    failures: List[str] = []
    by_id: Dict[str, Dict[str, Any]] = {}
    for idx, vec in enumerate(vectors):
        vid = vec.get("id") if isinstance(vec, dict) else None
        label = vid if isinstance(vid, str) else f"<vector #{idx}>"
        if not isinstance(vec, dict):
            failures.append(f"{label}: vector is not an object")
            continue
        if isinstance(vid, str):
            if vid in by_id:
                failures.append(f"{label}: duplicate id")
            else:
                by_id[vid] = vec
            if not KEBAB_RE.match(vid):
                failures.append(f"{label}: id is not kebab-case")
        else:
            failures.append(f"{label}: missing or non-string id")
        failures.extend(f"{label}: {msg}" for msg in check_vector(vec, validator))

    failures.extend(check_docs(by_id))
    failures.extend(check_must_reject(validator))
    failures.extend(check_srs(validator))
    failures.extend(check_lp_version(validator))
    failures.extend(check_location_type(validator))
    failures.extend(check_jcs_self_test())

    if not vectors:
        failures.append("<file>: no vectors found")

    for line in failures:
        print(line)
    print(
        f"Checked {len(vectors)} vector(s), "
        f"{len(MUST_REJECT) + len(SRS_MUST_REJECT) + len(LP_VERSION_MUST_REJECT) + len(LOCATION_TYPE_MUST_REJECT)} must-reject case(s) "
        f"and {len(SRS_MUST_ACCEPT) + len(LP_VERSION_MUST_ACCEPT) + len(LOCATION_TYPE_MUST_ACCEPT)} must-accept case(s); "
        f"{len(failures)} failure(s)."
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
