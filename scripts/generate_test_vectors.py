#!/usr/bin/env python3
"""Generate the golden encoding test vectors in test-vectors/encoding.json.

Each vector holds a Location Protocol payload together with every artifact of
the encoding pipeline (docs/spec-page/implementation/encoding.md):

    payload (JSON object)
      -> canonical_json   RFC 8785 JSON Canonicalization Scheme (JCS); used
                          where a JSON string is needed, never hashed
      -> cbor_hex         CBOR map, RFC 8949 section 4.2 Core Deterministic
                          Encoding (cbor2.dumps(payload, canonical=True))
      -> base64url        unpadded Base64url (RFC 4648 section 5) of the CBOR
      -> sha256           SHA-256 over the CBOR bytes

The payloads are defined in code (VECTOR_INPUTS) and everything else is
computed, so the output is deterministic. Every payload is validated against
json-schema/schema.json with the Draft 07 validator, and the two payloads the
docs already quote (the minimal coordinate example and the GeoJSON worked
example) are cross-checked against the docs text.

Usage:
    python scripts/generate_test_vectors.py           # (re)write the JSON file
    python scripts/generate_test_vectors.py --check   # exit 1 if file is stale
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cbor2
from jsonschema import Draft7Validator

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCHEMA = REPO_ROOT / "json-schema" / "schema.json"
DEFAULT_OUTPUT = REPO_ROOT / "test-vectors" / "encoding.json"
ENCODING_DOC = REPO_ROOT / "docs" / "spec-page" / "implementation" / "encoding.md"
EXAMPLES_DOC = REPO_ROOT / "docs" / "spec-page" / "implementation" / "examples.md"

# lp_version in every vector is the spec version, from VERSION at the repo root.
LP_VERSION = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
CRS84_URN = "urn:ogc:def:crs:OGC:1.3:CRS84"
EPSG_4326 = "http://www.opengis.net/def/crs/EPSG/0/4326"

# Spec sample content identifiers (docs/spec-page/specification/composable-fields.md).
SAMPLE_CID = "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"
SAMPLE_STAMP_CID = "bafybeihdwdcefgh4dqkjv67uzcmw7ojee6xedzdetojuzjevtenxquvyku"
# Sample attributes_schema, `json:inline:` plus base64 of {"type":"object"}.
SAMPLE_ATTRIBUTES_SCHEMA = "json:inline:eyJ0eXBlIjoib2JqZWN0In0="

# Anchor quoted in encoding.md ("Code Snippets and Examples"). The hash itself
# changes with lp_version; check_doc_anchors compares it with the doc instead.
WORKED_EXAMPLE_HEX_PREFIX = "a563737273"

# Extension keys sized to straddle the CBOR text-string header boundary: up to
# 23 bytes the length shares the initial byte (0x60 + n); at 24 bytes and above
# a separate length byte follows (0x78 0x18 ...).
KEY_23 = "k23_" + "x" * 19
KEY_24 = "k24_" + "x" * 20
KEY_25 = "k25_" + "x" * 21
assert (len(KEY_23.encode()), len(KEY_24.encode()), len(KEY_25.encode())) == (23, 24, 25)


def payload(location_type: str, location: Any, srs: str = CRS84, **optional: Any) -> Dict[str, Any]:
    """Build a payload with the four required fields plus any optional ones."""
    body: Dict[str, Any] = {
        "lp_version": LP_VERSION,
        "srs": srs,
        "location_type": location_type,
        "location": location,
    }
    body.update(optional)
    return body


def point(coordinates: List[float]) -> Dict[str, Any]:
    return {"type": "Point", "coordinates": coordinates}


def scaled(x: int, y: int, scale: int) -> Dict[str, int]:
    return {"x": x, "y": y, "scale": scale}


# (id, description, payload). Order here is the order in the output file.
VECTOR_INPUTS: List[Tuple[str, str, Dict[str, Any]]] = [
    (
        "coordinate-decimal-minimal",
        "Smallest valid payload: the four required fields with a coordinate-decimal+lon-lat "
        "location. Same payload as the Python example in implementation/examples.md. Both "
        "coordinates are float64 (CBOR 0xfb).",
        payload("coordinate-decimal+lon-lat", [-74.006, 40.7128]),
    ),
    (
        "geojson-point-worked-example",
        "The worked example from implementation/encoding.md. Shows that CBOR key order "
        "(srs, location, lp_version, location_type, event_timestamp) differs from the "
        "alphabetical order of canonical_json, and that the nested GeoJSON object is also "
        "sorted by encoded key (type before coordinates).",
        payload(
            "geojson-point",
            point([-103.771556, 44.967243]),
            event_timestamp=1750893480,
        ),
    ),
    (
        "srs-urn-form",
        "The URN form of the CRS84 identifier in srs, a longer text string than the HTTP form.",
        payload("coordinate-decimal+lon-lat", [-74.006, 40.7128], srs=CRS84_URN),
    ),
    (
        "coordinate-decimal-lat-lon",
        "coordinate-decimal+lat-lon: the point from coordinate-decimal-minimal with latitude "
        "first, under the EPSG:4326 identifier, whose axis order is also latitude, longitude. "
        "The array is encoded in payload order; an encoder must not reorder it.",
        payload("coordinate-decimal+lat-lon", [40.7128, -74.006], srs=EPSG_4326),
    ),
    (
        "geojson-point-elevation",
        "GeoJSON Point whose position has three elements (longitude, latitude, elevation in "
        "metres). The array header is 0x83.",
        payload("geojson-point", point([-122.4194, 37.7749, 16.5])),
    ),
    (
        "geojson-line",
        "GeoJSON LineString with two positions.",
        payload(
            "geojson-line",
            {"type": "LineString", "coordinates": [[-74.006, 40.7128], [-73.9857, 40.7484]]},
        ),
    ),
    (
        "geojson-polygon",
        "GeoJSON Polygon with one closed ring of five positions (first equals last). "
        "Exercises nested arrays three levels deep.",
        payload(
            "geojson-polygon",
            {
                "type": "Polygon",
                "coordinates": [
                    [
                        [-74.01, 40.7],
                        [-73.9, 40.7],
                        [-73.9, 40.8],
                        [-74.01, 40.8],
                        [-74.01, 40.7],
                    ]
                ],
            },
        ),
    ),
    (
        "h3-cell",
        "H3 cell index as a 15-character lowercase hexadecimal string.",
        payload("h3", "8928308280fffff"),
    ),
    (
        "geohash-cell",
        "Geohash string of 12 characters.",
        payload("geohash", "9q8yyk8ytpxr"),
    ),
    (
        "wkt-point",
        "Well-Known Text location. Whitespace inside the string is significant and preserved.",
        payload("wkt", "POINT (-74.006 40.7128)"),
    ),
    (
        "address-ascii",
        "Plain ASCII address string.",
        payload("address", "1600 Example Street, Springfield, EX 12345, USA"),
    ),
    (
        "address-unicode",
        "Address with accented Latin characters and a CJK character. canonical_json is "
        "written with ensure_ascii=false (no \\u escapes); the CBOR text string is UTF-8 and "
        "its length header counts bytes, not characters.",
        payload("address", "Rue de l'Église 12, Zürich, 東京"),
    ),
    (
        "scaled-coordinates-small-ints",
        "Integers around the CBOR 23/24 and 255/256 boundaries: 23 is a one-byte item "
        "(0x17), 24 needs a following byte (0x18 0x18), and 255 is the largest one-byte "
        "argument (0x18 0xff).",
        payload("scaledCoordinates", scaled(23, 24, 255)),
    ),
    (
        "scaled-coordinates-uint16-boundary",
        "Integers around the CBOR 255/256 and 65535/65536 boundaries: 256 and 65535 take "
        "a two-byte argument (0x19), 65536 takes a four-byte argument (0x1a).",
        payload("scaledCoordinates", scaled(256, 65535, 65536)),
    ),
    (
        "scaled-coordinates-uint32-boundary",
        "Integers around the CBOR 4294967295/4294967296 boundary: 4294967295 takes a "
        "four-byte argument (0x1a), 4294967296 takes an eight-byte argument (0x1b).",
        payload("scaledCoordinates", scaled(4294967295, 4294967296, 1)),
    ),
    (
        "scaled-coordinates-negative",
        "Negative integers encoded as CBOR major type 1: -1 is 0x20, -24 is 0x37, -25 "
        "needs a following byte (0x38 0x18), and -257 takes a two-byte argument (0x39).",
        payload("scaledCoordinates", scaled(-24, -25, 1000000)),
    ),
    (
        "float-width-float16",
        "Coordinates exactly representable in IEEE 754 half precision, so deterministic "
        "encoding emits the 2-byte form (0xf9): 0.5 is f93800 and -33.25 is f9d028. Preferred "
        "serialization requires the shortest float that preserves the value.",
        payload("coordinate-decimal+lon-lat", [0.5, -33.25]),
    ),
    (
        "float-width-float32",
        "100.0078125 (100 + 1/128) needs 14 significant bits, which exceeds half precision "
        "but is exact in single precision, so it is emitted as a 4-byte float (0xfa); "
        "-33.25 in the same array still fits half precision (0xf9). Each array element is "
        "reduced independently.",
        payload("coordinate-decimal+lon-lat", [100.0078125, -33.25]),
    ),
    (
        "float-width-float64",
        "Ordinary decimal coordinates such as 0.1 and 40.7128 are not exact in binary, so "
        "they stay at double precision (0xfb).",
        payload("coordinate-decimal+lon-lat", [0.1, 40.7128]),
    ),
    (
        "float-width-float64-near-float32",
        "100.00781250000001 differs from the float32-exact value 100.0078125 by one float64 "
        "ulp, so narrowing would change the value and the 8-byte form (0xfb) is required.",
        payload("coordinate-decimal+lon-lat", [100.00781250000001, 13.5]),
    ),
    (
        "event-timestamp-uint32",
        "event_timestamp 1750893480 (the sample used across the spec) is a four-byte "
        "unsigned integer (0x1a).",
        payload("coordinate-decimal+lon-lat", [-74.006, 40.7128], event_timestamp=1750893480),
    ),
    (
        "event-timestamp-uint64",
        "event_timestamp 4294967296 (2^32) is the first value needing an eight-byte "
        "unsigned integer argument (0x1b).",
        payload("coordinate-decimal+lon-lat", [-74.006, 40.7128], event_timestamp=4294967296),
    ),
    (
        "media-cid-and-type",
        "media_data holds the spec sample CID and media_type its MIME type.",
        payload(
            "geojson-point",
            point([-122.4194, 37.7749]),
            media_data=SAMPLE_CID,
            media_type="image/jpeg",
        ),
    ),
    (
        "attributes-and-schema",
        "attributes is a JSON-encoded string in RFC 8785 form (a string inside a CBOR text "
        "string, not a nested map); attributes_schema uses the json:inline: prefix notation.",
        payload(
            "geojson-point",
            point([-103.771556, 44.967243]),
            attributes='{"height_m":12.5,"species":"Quercus alba"}',
            attributes_schema=SAMPLE_ATTRIBUTES_SCHEMA,
        ),
    ),
    (
        "stamp-and-stamp-type",
        "stamp_type and stamp together, with stamp as a CID reference.",
        payload(
            "geojson-point",
            point([-103.771556, 44.967243]),
            event_timestamp=1732552800,
            media_data=SAMPLE_CID,
            media_type="image/jpeg",
            stamp_type="proofmode",
            stamp=SAMPLE_STAMP_CID,
        ),
    ),
    (
        "extensions-nested-key-order",
        "extensions with nested maps whose keys are deliberately out of order. CBOR sorts "
        "by encoded key, so a shorter key sorts before a longer one (b, c, aa, bb) even "
        "when alphabetical order differs; canonical_json sorts by code unit (aa, b, bb, c) "
        "instead. Nested maps follow the same rule at every depth.",
        payload(
            "coordinate-decimal+lon-lat",
            [-74.006, 40.7128],
            extensions={
                "zz": 1,
                "bb": {"y": 2, "xx": 3, "z": {"b": 1, "aa": 2, "a": 3}},
                "aa": [{"d": 1, "c": 2}],
                "c": True,
                "b": None,
            },
        ),
    ),
    (
        "extensions-key-length-boundaries",
        "extensions keys of 23, 24 and 25 bytes. A 23-byte text string key has a one-byte "
        "header (0x77); 24 and 25 bytes need a length byte (0x78 0x18, 0x78 0x19). Encoded "
        "keys are compared bytewise, so the 23-byte key sorts before the 24-byte key, and "
        "that before the 25-byte key, regardless of insertion order.",
        payload(
            "coordinate-decimal+lon-lat",
            [-74.006, 40.7128],
            extensions={KEY_25: 3, KEY_23: 1, KEY_24: 2},
        ),
    ),
    (
        "extensions-unicode-keys",
        "extensions with non-ASCII keys. Keys are compared as encoded CBOR text strings, so "
        "the length header decides first: 'z' (1 byte), then 'é' (2 bytes), then '東' "
        "(3 bytes). canonical_json sorts by UTF-16 code unit instead (z, é, 東), which "
        "coincides here; the sorted-by-length order is what the CBOR bytes follow.",
        payload(
            "coordinate-decimal+lon-lat",
            [-74.006, 40.7128],
            extensions={"東": "tokyo", "é": "accent", "z": "ascii"},
        ),
    ),
    (
        "canonical-json-number-forms",
        "Numbers whose RFC 8785 form differs from a general-purpose JSON library's. "
        "canonical_json writes 1e-7 and 0.000001 as ECMAScript does; Python's json "
        "module writes 1e-07 and 1e-06. The CBOR bytes are unaffected: both are float64.",
        payload(
            "coordinate-decimal+lon-lat",
            [1e-7, 51.4778],
            extensions={"micro": 0.000001, "pico": 1.5e-10},
        ),
    ),
    (
        "canonical-json-astral-keys",
        "extensions keys outside the Basic Multilingual Plane. RFC 8785 sorts member names "
        "by UTF-16 code units, so U+1F600 (surrogates D83D DE00) sorts before U+FB01; "
        "sorting by code point would put U+FB01 first. CBOR sorts by encoded key, where "
        "U+FB01 (3 UTF-8 bytes) comes before U+1F600 (4 bytes).",
        payload(
            "coordinate-decimal+lon-lat",
            [-74.006, 40.7128],
            extensions={"\ufb01": "ligature", "\U0001F600": "emoji"},
        ),
    ),
    (
        "whole-number-floats",
        "Whole numbers written as floats. JSON does not distinguish 45.0 from 45, so the "
        "whole-number rule encodes every whole number of magnitude at most 2^53 - 1 as a "
        "CBOR integer: the coordinates -104.0 and 45.0 encode as 0x3867 and 0x182d, "
        "event_timestamp 1750893480.0 as 0x1a685c83a8, 9007199254740991.0 (2^53 - 1) as a "
        "64-bit integer, and -0.0 as 0x00. 1e16 is larger than 2^53 - 1, so it stays a "
        "float (float64, 0xfb). canonical_json writes the integers without a fraction, as "
        "RFC 8785 does.",
        payload(
            "coordinate-decimal+lon-lat",
            [-104.0, 45.0],
            event_timestamp=1750893480.0,
            extensions={"max_safe": 9007199254740991.0, "negative_zero": -0.0, "too_large": 1e16},
        ),
    ),
    (
        "whole-number-large-integer",
        "An integer above 2^53 - 1, 1152921504606846976 (2^60), held as an integer. The "
        "whole-number rule makes it a float whatever type holds it, so it encodes as the "
        "float32 0xfa5d800000, as a JavaScript encoder writes it. canonical_json writes it "
        "as ECMAScript does, 1152921504606847000.",
        payload(
            "coordinate-decimal+lon-lat",
            [-74.006, 40.7128],
            extensions={"large_integer": 2**60},
        ),
    ),
    (
        "deprecated-proof-object",
        "Deprecated proof object {stamp_types, stamps}, still accepted by the schema in every "
        "0.x version of the specification. Encoded like any other nested map.",
        payload(
            "geojson-point",
            point([-122.4194, 37.7749]),
            proof={"stamp_types": "proofmode", "stamps": SAMPLE_STAMP_CID},
        ),
    ),
]


MAX_SAFE_INTEGER = 2**53 - 1


def jcs_number(value: float) -> str:
    """Write a number as RFC 8785 section 3.2.2.3 requires (ECMAScript Number::toString).

    repr() gives the shortest digits that round-trip, as ECMAScript requires;
    this function only moves the decimal point and picks the exponent form.
    """
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError("NaN and Infinity have no JSON form")
    if value == 0:
        return "0"  # also for -0.0
    mantissa, _, exp = repr(abs(value)).partition("e")
    int_part, _, frac_part = mantissa.partition(".")
    raw = int_part + frac_part
    digits = raw.lstrip("0").rstrip("0")
    # value = int(digits) * 10**power
    power = int(exp or 0) - len(frac_part) + (len(raw.lstrip("0")) - len(digits))
    k = len(digits)
    n = k + power  # ECMAScript's n: value = 0.d1d2...dk * 10**n
    if k <= n <= 21:
        text = digits + "0" * (n - k)
    elif 0 < n <= 21:
        text = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        text = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        text = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + ("+" if e >= 0 else "-") + str(abs(e))
    return ("-" if value < 0 else "") + text


def canonical_json(value: Any) -> str:
    """RFC 8785 (JCS) canonical JSON (step 2 of the encoding procedures).

    Members are sorted by the UTF-16 code units of their names, numbers are
    written as ECMAScript does, and strings use JSON's minimal escaping.
    """
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return jcs_number(large_integer_as_float(value) if abs(value) > MAX_SAFE_INTEGER else float(value))
    if isinstance(value, float):
        return jcs_number(value)
    if isinstance(value, str):
        # json.dumps escapes exactly '"', '\\' and U+0000..U+001F, with the
        # short forms \b \t \n \f \r, as RFC 8785 section 3.2.2.2 does.
        value.encode("utf-8")  # raises on lone surrogates, which JCS rejects
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ",".join(canonical_json(v) for v in value) + "]"
    if isinstance(value, dict):
        keys = sorted(value, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(f"{canonical_json(k)}:{canonical_json(value[k])}" for k in keys) + "}"
    raise TypeError(f"no JSON form for {type(value).__name__}")


def large_integer_as_float(value: int) -> float:
    """An integer above 2**53 - 1 as the float the whole-number rule requires."""
    as_float = float(value)
    if int(as_float) != value:
        raise ValueError(f"integer {value} has no exact float form and cannot appear in a payload")
    return as_float


def reduce_numbers(value: Any) -> Any:
    """Apply the whole-number rule of the encoding procedures.

    A float whose value is a whole number of magnitude at most 2**53 - 1
    becomes an int (so 45.0 -> 45 and -0.0 -> 0), and an int of larger
    magnitude becomes a float; floats are left for cbor2 to encode in their
    shortest exact width.
    """
    if isinstance(value, float) and value.is_integer() and abs(value) <= MAX_SAFE_INTEGER:
        return int(value)
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) > MAX_SAFE_INTEGER:
        return large_integer_as_float(value)
    if isinstance(value, dict):
        return {k: reduce_numbers(v) for k, v in value.items()}
    if isinstance(value, list):
        return [reduce_numbers(v) for v in value]
    return value


def encode(body: Dict[str, Any]) -> Dict[str, str]:
    """Run the encoding pipeline on one payload."""
    cbor_bytes = cbor2.dumps(reduce_numbers(body), canonical=True)
    return {
        "canonical_json": canonical_json(body),
        "cbor_hex": cbor_bytes.hex(),
        "base64url": base64.urlsafe_b64encode(cbor_bytes).rstrip(b"=").decode("ascii"),
        "sha256": hashlib.sha256(cbor_bytes).hexdigest(),
    }


def build_document(schema_path: Path) -> Dict[str, Any]:
    """Compute the full test vector document, validating every payload."""
    validator = Draft7Validator(json.loads(schema_path.read_text(encoding="utf-8")))
    seen = set()
    vectors: List[Dict[str, Any]] = []
    for vector_id, description, body in VECTOR_INPUTS:
        if vector_id in seen:
            raise SystemExit(f"Duplicate vector id: {vector_id}")
        seen.add(vector_id)
        errors = sorted(validator.iter_errors(body), key=lambda e: list(e.path))
        if errors:
            details = "; ".join(f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in errors)
            raise SystemExit(f"Vector {vector_id} does not validate against the schema: {details}")
        vectors.append({"id": vector_id, "description": description, "payload": body, **encode(body)})

    return {
        "description": (
            "Golden test vectors for the Location Protocol encoding pipeline. Each vector "
            "gives a payload and the exact canonical JSON, CBOR bytes, Base64url string, and "
            "SHA-256 hash an implementation must produce for it. Generated by "
            "scripts/generate_test_vectors.py; do not edit by hand."
        ),
        "encoding": {
            "cbor": "RFC 8949 section 4.2 Core Deterministic Encoding",
            "base64url": "RFC 4648 section 5, no padding",
            "hash": "SHA-256 over the CBOR bytes",
        },
        "vectors": vectors,
    }


def check_doc_anchors(document: Dict[str, Any]) -> List[str]:
    """Cross-check vectors the docs already quote; return failure messages."""
    by_id = {v["id"]: v for v in document["vectors"]}
    failures: List[str] = []

    worked = by_id["geojson-point-worked-example"]
    if not worked["cbor_hex"].startswith(WORKED_EXAMPLE_HEX_PREFIX):
        failures.append("geojson-point-worked-example: cbor_hex does not start with the documented prefix")

    for vector_id, doc in (
        ("geojson-point-worked-example", ENCODING_DOC),
        ("coordinate-decimal-minimal", EXAMPLES_DOC),
    ):
        if not doc.is_file():
            failures.append(f"{vector_id}: {doc} not found to cross-check")
            continue
        text = doc.read_text(encoding="utf-8")
        vector = by_id[vector_id]
        keys = ("cbor_hex", "base64url", "sha256") if doc is ENCODING_DOC else ("base64url",)
        for key in keys:
            if vector[key] not in text:
                failures.append(f"{vector_id}: {key} not found in {doc.relative_to(REPO_ROOT)}")
    return failures


def render(document: Dict[str, Any]) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate (or check) the golden encoding test vectors.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Regenerate in memory and exit 1 if the output file differs; write nothing.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output file (default: test-vectors/encoding.json).",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=DEFAULT_SCHEMA,
        help="Canonical payload schema (default: json-schema/schema.json).",
    )
    args = parser.parse_args()

    document = build_document(args.schema)
    failures = check_doc_anchors(document)
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    rendered = render(document)

    if args.check:
        if not args.output.is_file():
            print(f"{args.output} does not exist; run scripts/generate_test_vectors.py.")
            return 1
        try:
            committed = json.loads(args.output.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"{args.output} is not valid JSON ({exc}); regenerate it.")
            return 1
        committed_by_id = {v.get("id"): v for v in committed.get("vectors", [])}
        fresh_by_id = {v["id"]: v for v in document["vectors"]}
        stale = [vid for vid, v in fresh_by_id.items() if committed_by_id.get(vid) != v]
        stale += [str(vid) for vid in committed_by_id if vid not in fresh_by_id]
        if stale or args.output.read_text(encoding="utf-8") != rendered:
            for vid in stale:
                print(f"Differs: {vid}")
            if not stale:
                print("Differs: top-level fields or formatting (no vector ids differ)")
            print(f"{args.output} is out of date; run scripts/generate_test_vectors.py.")
            return 1
        print(f"{args.output} is up to date ({len(document['vectors'])} vectors).")
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"Wrote {len(document['vectors'])} vectors to {args.output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
