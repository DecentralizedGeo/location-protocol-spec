# Changelog

All notable changes to the Location Protocol specification, its JSON Schema and its test vectors are recorded here. Versions follow [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). While the major version is `0`, a minor release may contain breaking changes; each one is listed under **Breaking** with what to change.

The version of the specification is in the [`VERSION`](VERSION) file, and payloads written for a version carry it in `lp_version`.

## [0.3.0] - Unreleased

### Breaking

Payloads, encoders, parsers and EAS integrations written for 0.2.0 need the changes below.

- **`lp_version` is the specification version.** Payloads written for this release carry `"lp_version": "0.3.0"`. The 0.2.0 examples used `"1.0.0"`, which never named a released version. The value must be a SemVer 2.0.0 version: numeric parts have no leading zeros (`01.0.0` is rejected), only ASCII digits are accepted, and build metadata (`+…`) is rejected. A pre-release suffix such as `0.3.0-rc.1` is now accepted.
- **`srs` must be an HTTP(S) URI or a URN.** The schema now rejects shorthand codes such as `"EPSG:4326"`, which 0.2.0 accepted. Replace them with the OGC identifier, for example `http://www.opengis.net/def/crs/EPSG/0/4326` or `urn:ogc:def:crs:EPSG::4326` (see the mapping table in the [SRS appendix](docs/spec-page/appendices/srs.md)). The scheme must be lower case.
- **Coordinate order comes from `location_type`, never from `srs`.** See [Axis Order](docs/spec-page/specification/location-types.md#axis-order).
- **GeoJSON locations must have valid `coordinates`.** `coordinates` is now required, and its shape is checked: a position has at least two numbers, a LineString at least two positions, and each Polygon ring at least four positions. 0.2.0 checked only `type`.
- **H3 indexes must be cell indexes.** The pattern is now `8` followed by 14 lower-case hex digits. 0.2.0 also accepted values starting with `9`, `a` or `b`, which are not cell indexes.
- **Geohashes are limited to 13 characters.** Longer values were accepted in 0.2.0.
- **Pattern-checked values reject a trailing newline.** `lp_version`, `h3` and `geohash` values ending in `\n` were accepted by validators whose `$` matches before a final newline, such as Python's, in 0.2.0.
- **Encoding pipeline.** The [encoding procedures](docs/spec-page/implementation/encoding.md) changed in ways that change encoded output and hashes:
  - The transport encoding is unpadded Base64url (RFC 4648 §5), not padded standard Base64.
  - CBOR follows the RFC 8949 Core Deterministic Encoding Requirements. Map keys are ordered by their encoded bytes (shorter keys first), not alphabetically, and the CBOR input is the payload as a map, not the JSON text.
  - SHA-256 over the CBOR bytes is the payload hash; it was a recommendation in 0.2.0.
  - Whole numbers are CBOR integers. A number whose value is a whole number of magnitude at most 2^53 − 1 MUST be encoded as a CBOR integer, even if the producer's language holds it as a float: `45.0` encodes as `45`, and `-0.0` as `0`. Encoders whose CBOR library writes such values as floats, such as Python's `cbor2`, must convert them first. An integer above 2^53 − 1 is encoded as the nearest float, whatever type holds it.
  - Where the specification derives a JSON string from the payload, such as the EAS `location` field, it is the [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) (JCS) canonical form. Alphabetical key sorting with a general-purpose JSON library is no longer enough, because libraries write numbers such as `1e-7` differently.
- **EAS reference schema.** The reference schema is now `string lp_version, string srs, string location_type, string location`, with composable fields appended as fields of their own. It replaces the 0.2.0 schema, whose `uint8 lp_version` cannot hold a version string. See the [EAS appendix](docs/spec-page/appendices/eas-integration.md#schema-registration).

### Deprecated

- **`proof`.** The `proof` object is replaced by two top-level fields: `proof.stamp_types` becomes `stamp_type`, and `proof.stamps` becomes `stamp`. The schema accepts `proof` in every 0.x version, and 1.0.0 removes it. Parsers should read `proof` as the flat fields and warn; if a payload has both, the flat fields win.
- **Shorthand `srs` codes in input.** An application may still accept a shorthand code from a user, but must convert it to an OGC identifier before it writes a payload.

### Added

- Location types `coordinate-decimal+lat-lon` (latitude first) and `geojson` (any supported GeoJSON geometry).
- Custom location types. A `location_type` named `<namespace>.<type>.v<major>`, such as `community.what3words.v1`, is accepted by the schema, which does not check its `location`. Whoever defines a custom type, or a custom `stamp_type`, must publish how to read it.
- `scaledCoordinates` defines `scale`: the coordinate values are `x / scale` and `y / scale`.
- The `wkt` type cites OGC Simple Features 1.2.1 (OGC 06-103r4), which includes `Z` and `M` coordinates.
- Guidance for reference systems outside the OGC registry: the `srs` URI or URN should resolve to a WKT2 (ISO 19162:2019) or PROJJSON definition.
- The URN form of OGC CRS identifiers, alongside the HTTP URI form.
- Off-chain EAS attestations: the EIP-712 structure, the UID computation, how integers are written in JSON, verification steps, and what a valid signature does and does not prove.
- Field-level EAS attestations encode an optional field the payload omits as its zero value (`0` or `""`), and readers treat a zero value as absent.
- "What a Signature Covers" in the encoding guide. It says which bytes are signed in each case: the payload hash for a payload signature, and the EIP-712 attestation message for EAS. The payload hash is not signed in a field-level EAS attestation.
- Core concepts: Location Stamp, Digital Keys and Digital Signature.
- Each release's schema has a versioned `$id`, the schema file at the release tag (`…/refs/tags/v0.3.0/json-schema/schema.json`), and validators select the schema by `lp_version`.
- Golden encoding test vectors in [`test-vectors/`](test-vectors/), with a generator, an independent validator and CI.
- A Dart script that verifies EIP-712 and EAS off-chain attestations ([`scripts/eip-verification/`](scripts/eip-verification/)).
- Versioned documentation: each release is published in its own folder, with a version selector.

### Changed

- Signing is optional. A Location Record can be unsigned, and the docs no longer imply that a signature or a stamp is required.
- Doc examples use snake_case field names, integer `event_timestamp` values and the current `lp_version`. CI validates them against the schema, checks that the examples marked invalid are rejected, and fails on an example that is not valid JSON.
- The `srs` schema no longer sets `"format": "uri"`. Its pattern alone decides what is accepted, so validators that check formats and those that do not give the same result.
- `stamp_type` and `stamp` accept empty strings, as an attestation schema that includes them writes when a record has no stamp.
- Strings are encoded as given. 0.2.0 forbade leading and trailing whitespace. Writers should still avoid it, but encoders must not trim or alter a string.
- A writer that turns an object into a JSON string value, such as `attributes`, should use RFC 8785 form, so the same data gives the same string. The `attributes` examples are now in that form.
- The schema says what it checks: the structure the protocol relies on, not every rule of GeoJSON, WKT, H3 or Geohash, which values must still follow.
- The versioning policy states how 0.x releases are versioned, and when deprecated fields are removed.

### Fixed

- The JavaScript encoding example uses `cborg` 7.0.0 or later with `rfc8949EncodeOptions`, and its round-trip check compares values, not key order. The `cbor-x` defaults it used did not sort map keys, so its output was not deterministic.
- The Solidity examples compile against the EAS contracts (solc 0.8.28, `eas-contracts` 1.9.0). The verifier no longer accepts an unknown UID, and it checks the schema, revocation and expiry.
- The EAS SDK example passes `time` and `refUID`, which `signOffchainAttestation` requires.
- The encoding procedures no longer route the payload pipeline into EAS schema encoding. EAS attestations do not use the CBOR or Base64url steps, and the field-level schema's values MUST be passed to `SchemaEncoder` in the order of the registered schema string.
- The EAS troubleshooting text had the revocable rule backwards: EAS rejects a revocable attestation under a non-revocable schema.

## [0.2.0] - 2026-12-13

`v0.2.0-rc.1` plus two fixes.

### Fixed

- The schema accepts `h3`, `geohash`, `wkt` and `address` payloads. The `location` property used `oneOf`, and because `wkt` and `address` accept any string, those payloads matched more than one branch and were rejected. It now uses `anyOf`.
- Examples use integer `event_timestamp` values; three gave ISO 8601 strings, which the schema rejects. The worked example in the encoding guide was regenerated.

## [0.2.0-rc.1] - 2026-02-13

Release candidate for 0.2.0. See the [release](https://github.com/DecentralizedGeo/location-protocol-spec/releases/tag/v0.2.0-rc.1).

## [0.1.0] - 2025-09-09

First published version. See the [release](https://github.com/DecentralizedGeo/location-protocol-spec/releases/tag/0.1.0).

[0.3.0]: https://github.com/DecentralizedGeo/location-protocol-spec/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/DecentralizedGeo/location-protocol-spec/compare/v0.2.0-rc.1...v0.2.0
[0.2.0-rc.1]: https://github.com/DecentralizedGeo/location-protocol-spec/compare/0.1.0...v0.2.0-rc.1
[0.1.0]: https://github.com/DecentralizedGeo/location-protocol-spec/releases/tag/0.1.0
