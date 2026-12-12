#!/usr/bin/env python3
"""Generate the golden encoding test vectors in test-vectors/encoding.json.

Each vector holds a Location Protocol payload together with every artifact of
the encoding pipeline (docs/spec-page/implementation/encoding.md):

    payload (JSON object)
      -> canonical_json   compact, keys sorted at every level (display only,
                          never hashed)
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

LP_VERSION = "1.0.0"
CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
CRS84_URN = "urn:ogc:def:crs:OGC:1.3:CRS84"
EPSG_4326 = "http://www.opengis.net/def/crs/EPSG/0/4326"

# Spec sample content identifiers (docs/spec-page/specification/composable-fields.md).
SAMPLE_CID = "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"
SAMPLE_STAMP_CID = "bafybeihdwdcefgh4dqkjv67uzcmw7ojee6xedzdetojuzjevtenxquvyku"
# Sample attributes_schema, `json:inline:` plus base64 of {"type":"object"}.
SAMPLE_ATTRIBUTES_SCHEMA = "json:inline:eyJ0eXBlIjoib2JqZWN0In0="

# Anchors quoted in encoding.md ("Code Snippets and Examples").
WORKED_EXAMPLE_SHA256 = "a006a832451386d371c4ceb2e562fda575d9e137efb574cadef1162ff2f92202"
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
        "encoding emits the 2-byte form (0xf9): 0.5 is f93800 and -33.25 is f9d02a. Preferred "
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
        "attributes is a JSON-encoded string (a string inside a CBOR text string, not a "
        "nested map); attributes_schema uses the json:inline: prefix notation.",
        payload(
            "geojson-point",
            point([-103.771556, 44.967243]),
            attributes='{"species": "Quercus alba", "height_m": 12.5}',
            attributes_schema=SAMPLE_ATTRIBUTES_SCHEMA,
        ),
    ),
    (
        "stamp-and-stamp-type",
        "stamp_type and stamp together (each requires the other), with stamp as a CID reference.",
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
        "when alphabetical order differs; canonical_json sorts alphabetically (aa, b, bb, c) "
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
        "(3 bytes). canonical_json sorts by code point instead (z, é, 東), which coincides "
        "here; the sorted-by-length order is what the CBOR bytes follow.",
        payload(
            "coordinate-decimal+lon-lat",
            [-74.006, 40.7128],
            extensions={"東": "tokyo", "é": "accent", "z": "ascii"},
        ),
    ),
    (
        "deprecated-proof-object",
        "Deprecated proof object {stamp_types, stamps}, still accepted by the schema until "
        "the next MAJOR version. Encoded like any other nested map.",
        payload(
            "geojson-point",
            point([-122.4194, 37.7749]),
            proof={"stamp_types": "proofmode", "stamps": SAMPLE_STAMP_CID},
        ),
    ),
]


def canonical_json(value: Any) -> str:
    """Compact JSON with keys sorted alphabetically at every level (step 2)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def encode(body: Dict[str, Any]) -> Dict[str, str]:
    """Run the encoding pipeline on one payload."""
    cbor_bytes = cbor2.dumps(body, canonical=True)
    return {
        "canonical_json": canonical_json(body),
        "cbor_hex": cbor_bytes.hex(),
        "base64url": base64.urlsafe_b64encode(cbor_bytes).rstrip(b"=").decode("ascii"),
        "sha256": hashlib.sha256(cbor_bytes).hexdigest(),
    }


def integral_floats(value: Any, path: str = "") -> List[str]:
    """Paths of floats with an integral value (1.0, -74.0).

    JSON cannot tell 1.0 from 1 across languages, yet CBOR encodes them
    differently, so vectors must not contain them (an open spec question).
    """
    if isinstance(value, float) and value.is_integer():
        return [path or "<root>"]
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in integral_floats(v, f"{path}/{k}")]
    if isinstance(value, list):
        return [p for i, v in enumerate(value) for p in integral_floats(v, f"{path}[{i}]")]
    return []


def build_document(schema_path: Path) -> Dict[str, Any]:
    """Compute the full test vector document, validating every payload."""
    validator = Draft7Validator(json.loads(schema_path.read_text(encoding="utf-8")))
    seen = set()
    vectors: List[Dict[str, Any]] = []
    for vector_id, description, body in VECTOR_INPUTS:
        if vector_id in seen:
            raise SystemExit(f"Duplicate vector id: {vector_id}")
        seen.add(vector_id)
        floats = integral_floats(body)
        if floats:
            raise SystemExit(f"Vector {vector_id} contains integral-valued float(s) at {', '.join(floats)}")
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
    if worked["sha256"] != WORKED_EXAMPLE_SHA256:
        failures.append("geojson-point-worked-example: sha256 differs from the value in encoding.md")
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
