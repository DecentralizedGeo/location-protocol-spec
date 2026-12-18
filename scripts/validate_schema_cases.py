#!/usr/bin/env python3
"""Check that the schema rejects and accepts the values it should.

Locks in the H3, geohash, srs, lp_version and location_type patterns and the
shape of a coordinate-decimal+lat-lon value, and that whole payloads for every
registered location type are accepted. Each must-reject case is a valid
control payload with one field broken; for location values the control itself
must still validate, so a case fails for the intended reason. The must-accept
lists keep the patterns from being tightened by accident, for example to OGC
identifiers only.

Prints one line per failure and a summary. Exits 1 on any failure; otherwise 0.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import List

from jsonschema import Draft7Validator

REPO_ROOT = Path(__file__).resolve().parents[1]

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



# Whole payloads the schema must accept, without lp_version, which is added from
# the VERSION file. Every registered location type, the boundaries of
# scaledCoordinates and event_timestamp, extensions, empty optional fields and a
# deprecated proof object. A schema that drops a location-type branch, or
# rejects a field the protocol defines, fails here.
PAYLOAD_MUST_ACCEPT = [('coordinate-decimal-minimal',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128]}),
 ('geojson-point-worked-example',
  {'srs': CRS84,
   'location_type': 'geojson-point',
   'location': {'type': 'Point', 'coordinates': [-103.771556, 44.967243]},
   'event_timestamp': 1750893480}),
 ('srs-urn-form',
  {'srs': 'urn:ogc:def:crs:OGC:1.3:CRS84',
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128]}),
 ('coordinate-decimal-lat-lon',
  {'srs': 'http://www.opengis.net/def/crs/EPSG/0/4326',
   'location_type': 'coordinate-decimal+lat-lon',
   'location': [40.7128, -74.006]}),
 ('geojson-point-elevation',
  {'srs': CRS84,
   'location_type': 'geojson-point',
   'location': {'type': 'Point', 'coordinates': [-122.4194, 37.7749, 16.5]}}),
 ('geojson-line',
  {'srs': CRS84,
   'location_type': 'geojson-line',
   'location': {'type': 'LineString', 'coordinates': [[-74.006, 40.7128], [-73.9857, 40.7484]]}}),
 ('geojson-polygon',
  {'srs': CRS84,
   'location_type': 'geojson-polygon',
   'location': {'type': 'Polygon',
                'coordinates': [[[-74.01, 40.7],
                                 [-73.9, 40.7],
                                 [-73.9, 40.8],
                                 [-74.01, 40.8],
                                 [-74.01, 40.7]]]}}),
 ('h3-cell',
  {'srs': CRS84,
   'location_type': 'h3',
   'location': '8928308280fffff'}),
 ('geohash-cell',
  {'srs': CRS84,
   'location_type': 'geohash',
   'location': '9q8yyk8ytpxr'}),
 ('wkt-point',
  {'srs': CRS84,
   'location_type': 'wkt',
   'location': 'POINT (-74.006 40.7128)'}),
 ('address-ascii',
  {'srs': CRS84,
   'location_type': 'address',
   'location': '1600 Example Street, Springfield, EX 12345, USA'}),
 ('address-unicode',
  {'srs': CRS84,
   'location_type': 'address',
   'location': "Rue de l'Église 12, Zürich, 東京"}),
 ('scaled-coordinates-small-ints',
  {'srs': CRS84,
   'location_type': 'scaledCoordinates',
   'location': {'x': 23, 'y': 24, 'scale': 255}}),
 ('scaled-coordinates-uint16-boundary',
  {'srs': CRS84,
   'location_type': 'scaledCoordinates',
   'location': {'x': 256, 'y': 65535, 'scale': 65536}}),
 ('scaled-coordinates-uint32-boundary',
  {'srs': CRS84,
   'location_type': 'scaledCoordinates',
   'location': {'x': 4294967295, 'y': 4294967296, 'scale': 1}}),
 ('scaled-coordinates-negative',
  {'srs': CRS84,
   'location_type': 'scaledCoordinates',
   'location': {'x': -24, 'y': -25, 'scale': 1000000}}),
 # Readers read numbers by value, so whole-number floats count as integers.
 ('scaled-coordinates-whole-number-floats',
  {'srs': CRS84,
   'location_type': 'scaledCoordinates',
   'location': {'x': -1224194.0, 'y': 3.77749e5, 'scale': 10000.0}}),
 ('float-width-float16',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [0.5, -33.25]}),
 ('float-width-float32',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [100.0078125, -33.25]}),
 ('float-width-float64',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [0.1, 40.7128]}),
 ('float-width-float64-near-float32',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [100.00781250000001, 13.5]}),
 ('event-timestamp-uint32',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128],
   'event_timestamp': 1750893480}),
 ('event-timestamp-uint64',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128],
   'event_timestamp': 4294967296}),
 ('media-cid-and-type',
  {'srs': CRS84,
   'location_type': 'geojson-point',
   'location': {'type': 'Point', 'coordinates': [-122.4194, 37.7749]},
   'media_data': 'bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi',
   'media_type': 'image/jpeg'}),
 ('attributes-and-schema',
  {'srs': CRS84,
   'location_type': 'geojson-point',
   'location': {'type': 'Point', 'coordinates': [-103.771556, 44.967243]},
   'attributes': '{"height_m":12.5,"species":"Quercus alba"}',
   'attributes_schema': 'json:inline:eyJ0eXBlIjoib2JqZWN0In0='}),
 ('stamp-and-stamp-type',
  {'srs': CRS84,
   'location_type': 'geojson-point',
   'location': {'type': 'Point', 'coordinates': [-103.771556, 44.967243]},
   'event_timestamp': 1732552800,
   'media_data': 'bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi',
   'media_type': 'image/jpeg',
   'stamp_type': 'proofmode',
   'stamp': 'bafybeihdwdcefgh4dqkjv67uzcmw7ojee6xedzdetojuzjevtenxquvyku'}),
 ('extensions-nested-key-order',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128],
   'extensions': {'zz': 1,
                  'bb': {'y': 2, 'xx': 3, 'z': {'b': 1, 'aa': 2, 'a': 3}},
                  'aa': [{'d': 1, 'c': 2}],
                  'c': True,
                  'b': None}}),
 ('extensions-key-length-boundaries',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128],
   'extensions': {'k25_xxxxxxxxxxxxxxxxxxxxx': 3,
                  'k23_xxxxxxxxxxxxxxxxxxx': 1,
                  'k24_xxxxxxxxxxxxxxxxxxxx': 2}}),
 ('extensions-unicode-keys',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128],
   'extensions': {'東': 'tokyo', 'é': 'accent', 'z': 'ascii'}}),
 ('json-number-forms',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [1e-07, 51.4778],
   'extensions': {'micro': 1e-06, 'pico': 1.5e-10}}),
 ('json-astral-keys',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128],
   'extensions': {'ﬁ': 'ligature', '😀': 'emoji'}}),
 ('whole-number-floats',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-104.0, 45.0],
   'event_timestamp': 1750893480.0,
   'extensions': {'max_safe': 9007199254740991.0, 'negative_zero': -0.0, 'too_large': 1e+16}}),
 ('whole-number-large-integer',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128],
   'extensions': {'large_integer': 1152921504606846976}}),
 ('deprecated-proof-object',
  {'srs': CRS84,
   'location_type': 'geojson-point',
   'location': {'type': 'Point', 'coordinates': [-122.4194, 37.7749]},
   'proof': {'stamp_types': 'proofmode',
             'stamps': 'bafybeihdwdcefgh4dqkjv67uzcmw7ojee6xedzdetojuzjevtenxquvyku'}}),
 ('empty-optional-fields',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128],
   'media_data': '',
   'media_type': '',
   'attributes': '',
   'attributes_schema': '',
   'stamp_type': '',
   'stamp': ''}),
 ('event-timestamp-zero',
  {'srs': CRS84,
   'location_type': 'coordinate-decimal+lon-lat',
   'location': [-74.006, 40.7128],
   'event_timestamp': 0})]

PAYLOAD_MUST_ACCEPT += [
    ("wkt-point-z", {"srs": CRS84, "location_type": "wkt", "location": "POINT Z (-74.006 40.7128 10)"}),
    ("geojson-any-geometry", {"srs": CRS84, "location_type": "geojson",
                              "location": {"type": "Polygon", "coordinates": [[[-74.01, 40.7], [-73.9, 40.7], [-73.9, 40.8], [-74.01, 40.7]]]}}),
    ("extensions-empty-object", {"srs": CRS84, "location_type": "coordinate-decimal+lon-lat", "location": [-74.006, 40.7128], "extensions": {}}),
    ("custom-location-type", {"srs": CRS84, "location_type": "community.what3words.v1", "location": "filled.count.soap"}),
]

LP_VERSION = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()


def check_payloads(validator: Draft7Validator) -> List[str]:
    failures = []
    for case_id, fields in PAYLOAD_MUST_ACCEPT:
        payload = {"lp_version": LP_VERSION, **fields}
        errors = list(validator.iter_errors(payload))
        if errors:
            failures.append(f"FAIL payload {case_id}: rejected ({errors[0].message})")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the schema's must-reject and must-accept cases.")
    parser.add_argument(
        "--schema",
        type=Path,
        default=REPO_ROOT / "json-schema" / "schema.json",
        help="Canonical payload schema (default: json-schema/schema.json).",
    )
    args = parser.parse_args()

    validator = Draft7Validator(json.loads(args.schema.read_text(encoding="utf-8")))
    failures: List[str] = []
    failures.extend(check_must_reject(validator))
    failures.extend(check_srs(validator))
    failures.extend(check_lp_version(validator))
    failures.extend(check_location_type(validator))
    failures.extend(check_payloads(validator))

    for line in failures:
        print(line)
    rejected = len(MUST_REJECT) + len(SRS_MUST_REJECT) + len(LP_VERSION_MUST_REJECT) + len(LOCATION_TYPE_MUST_REJECT)
    accepted = len(SRS_MUST_ACCEPT) + len(LP_VERSION_MUST_ACCEPT) + len(LOCATION_TYPE_MUST_ACCEPT) + len(PAYLOAD_MUST_ACCEPT)
    print(f"Checked {rejected} must-reject and {accepted} must-accept case(s); {len(failures)} failure(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
