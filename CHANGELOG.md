# Changelog

All notable changes to the Location Protocol specification, its JSON Schema, and the examples and tooling that support them are recorded here. Versions follow [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). While the major version is `0`, a minor release may contain breaking changes, and a patch release may add, tighten or relax rules, as long as every conforming payload, attestation and writer stays conforming. A record that claims a version is judged by the latest released patch of that minor version. Every rule that implementations must adopt is listed under **Breaking** with what to change.

The version of the specification is in the [`VERSION`](VERSION) file, and payloads written for a version carry it in `lp_version`.

## [0.3.1] - 2026-12-18

### Breaking

This is a patch release (see [Semantic Versioning](docs/spec-page/specification/schemas.md#semantic-versioning)). It mostly removes rules. The one new writer rule, on `scaledCoordinates`, could only affect a JSON payload: an EAS string already held integers under 0.3.0's RFC 8785, and no known writer writes whole-number floats there.

- A reader or validator that selects the schema by `lp_version` adds `0.3.1`.
- Writers write `scaledCoordinates` `x`, `y` and `scale` as JSON integers, with no fraction or exponent (`10000`, not `10000.0`). See [Location Types](docs/spec-page/specification/location-types.md).

### Added

- **Best practices for values.** The [Implementation Workflow](docs/spec-page/implementation/workflow.md#best-practices-for-values) guide has one section of advice on writing, reading, storing and verifying values: write JSON with a standard JSON library, compact, with finite numbers and integers within ±(2^53 − 1); parse JSON string fields before comparing them; decode `data` with the schema string, which the `SchemaRegistry` returns for the schema UID; keep `data`, and the off-chain envelope, as received; verify from `data` as stored and never re-encode it. These are advice, not conformance rules.

### Changed

- **`lp_version` is `0.3.1`.** Payloads written for this release carry `"lp_version": "0.3.1"`, and are validated against the schema at tag `v0.3.1`. The schema no longer defines `proof` (see Removed); otherwise only its `$id` and `lp_version` example change.
- **RFC 8785 (JCS) is no longer part of the specification.** 0.3.0 required writers to serialize an array or object `location`, and `extensions`, as RFC 8785 canonical JSON. Writers now write them as JSON, and the specification prescribes no form. Nothing in the specification relies on one value giving one string, and signatures and UIDs cover `data` as stored. This amends three 0.3.0 entries: the Breaking item "The EAS `location` string is RFC 8785", the Added item stating that in field-level EAS attestations any array or object value, such as `extensions`, is written as RFC 8785 JSON, and the Changed item that `attributes` should use RFC 8785 form. The examples use `JSON.stringify` in place of `canonicalize`.
- **The EAS schema rules are two short rules.** Writers write the zero value for a field the payload leaves out, and write an array or object value as JSON, which readers parse back. Everything else moves to the best-practices section. These 0.3.0 rules are dropped or become advice: readers MUST treat `""` in `extensions` as `{}`; a zero value means the field has no value (readers now read the value as written); readers MUST keep every field they decode (the appendix still says they keep application fields as decoded); writers MUST NOT trim or normalize a string; strings MUST be valid Unicode; and writers SHOULD write an application-defined value rather than an empty one where a field applies but has no value. `attributes` keeps its 0.3.0 rule: it SHOULD be valid JSON or a CID/URI. See [Schema Registration](docs/spec-page/appendices/eas-integration.md#schema-registration).
- **Patch releases may relax rules.** While the major version is `0`, a patch may add, tighten or relax rules, as long as every conforming payload, attestation and writer stays conforming. A record that claims `X.Y.Z` is judged by the latest released `X.Y.*` patch, and a reader that doesn't know `X.Y.Z` may validate it with the latest `X.Y` schema it knows. See [Semantic Versioning](docs/spec-page/specification/schemas.md#semantic-versioning).
- **Troubleshooting a signature failure** now says to verify against `data` as stored, never re-encoded from payload values.
- **Envelope integers.** The rule that writers MUST NOT write `chainId`, `time` or `expirationTime` as a JSON number greater than 2^53 − 1 is dropped. Writers still SHOULD write them as strings of decimal digits, and verifiers still accept either form.
- **Verifying and decoding are explained.** The EAS appendix says that checking the signature and UID needs only the envelope and `data`, that decoding needs the schema string and where to get it, what EAS adds to the EIP-712 signature, and that a verifier which checks a file against its own `signer` shows only that the file is consistent. The workflow diagram and step 5 include decoding, and the on-chain example fetches the schema string with `getSchema`.

### Removed

- **The deprecated `proof` object.** No known payload or EAS schema uses it. The schema no longer defines it, and the migration section and the EAS references are gone. The schema allows properties it doesn't define, so a payload that still carries `proof` validates. This amends the 0.3.0 Breaking item that the schema accepts `proof` in every 0.x version.

## [0.3.0] - 2026-12-15

### Breaking

Payloads, encoders, parsers and EAS integrations written for 0.2.0 need the changes below.

- **`lp_version` is the specification version.** Payloads written for this release carry `"lp_version": "0.3.0"`. The 0.2.0 examples used `"1.0.0"`, which never named a released version. The value must be a SemVer 2.0.0 version: numeric parts have no leading zeros (`01.0.0` is rejected), only ASCII digits are accepted, and build metadata (`+…`) is rejected. A pre-release suffix such as `0.3.0-rc.1` is now accepted.
- **`srs` must be an HTTP(S) URI or a URN.** The schema now rejects shorthand codes such as `"EPSG:4326"`, which 0.2.0 accepted. Replace them with the OGC identifier, for example `http://www.opengis.net/def/crs/EPSG/0/4326` or `urn:ogc:def:crs:EPSG::4326` (see the mapping table in the [SRS appendix](docs/spec-page/appendices/srs.md)). The scheme must be lower case.
- **Coordinate order comes from `location_type`, never from `srs`.** See [Axis Order](docs/spec-page/specification/location-types.md#axis-order).
- **GeoJSON locations must have valid `coordinates`.** `coordinates` is now required, and its shape is checked: a position has at least two numbers, a LineString at least two positions, and each Polygon ring at least four positions. 0.2.0 checked only `type`.
- **H3 indexes must be cell indexes.** The pattern is now `8` followed by 14 lower-case hex digits. 0.2.0 also accepted values starting with `9`, `a` or `b`, which are not cell indexes.
- **Geohashes are limited to 13 characters.** Longer values were accepted in 0.2.0.
- **Pattern-checked values reject a trailing newline.** `lp_version`, `h3` and `geohash` values ending in `\n` were accepted by validators whose `$` matches before a final newline, such as Python's, in 0.2.0.
- **CBOR encoding and the payload hash are removed.** 0.2.0's encoding procedures turned a payload into canonical CBOR and Base64, hashed the CBOR with SHA-256, and had a signer sign that hash. 0.3.0 removes the encoding page and all of these: a Location Record is signed as an EAS attestation, whose signature covers the payload fields as the schema ABI-encodes them (see [What an Attestation Covers](docs/spec-page/appendices/eas-integration.md#what-an-attestation-covers)). Implementations should drop the payload's CBOR, Base64 and hash steps. The 0.2.0 examples' single-payload schema, `string locationPayload`, which held the Base64 string, is replaced by the field-level reference schema below. A way to sign a payload outside EAS may come back in a later version as a separate, fully defined profile.
- **The EAS `location` string is RFC 8785.** When a location type's value is an array or an object, `location` is written to the EAS schema as [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) (JCS) canonical JSON. 0.2.0's EAS example wrote coordinates as plain text, such as `-103.771556, 44.967243`.
- **EAS reference schema.** The reference schema is now `string lp_version, string srs, string location_type, string location`, with composable fields appended as fields of their own. It replaces the 0.2.0 schema, `string srs, string location_type, string location, uint8 lp_version`, so 0.2.0 schema UIDs do not apply. See the [EAS appendix](docs/spec-page/appendices/eas-integration.md#schema-registration).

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
- Field-level EAS attestations encode an optional field the payload omits as its zero value (`0`, `""`, or `"{}"` for `extensions`). Readers keep every field they decode, and a zero value means the field has no value; readers treat `""` in `extensions` as `{}`.
- Field-level EAS attestations: each base or composable field's schema field uses the payload field's name, and `uint256` for `event_timestamp` or `string` for every other field; any array or object value, such as `extensions`, is written as RFC 8785 JSON; values are passed to `SchemaEncoder` in the order of the registered schema string, which matches them by position; a payload field the schema leaves out is not carried or signed; and readers rebuild the payload by parsing those JSON values back, keeping `location` as a string for a custom location type they don't know.
- Off-chain EAS verification checks that the UID computed from the schema string used to decode `data` equals the attestation's `schema`.
- "What an Attestation Covers" in the EAS appendix: off-chain, the EIP-712 signature covers the attestation message, including the ABI-encoded `data`; on-chain, the EAS contract records the attester and `data`, including for delegated and proxy attestations.
- Core concepts: Location Stamp, Digital Keys and Digital Signature.
- Each release's schema has a versioned `$id`, the schema file at the release tag (`…/refs/tags/v0.3.0/json-schema/schema.json`), and validators select the schema by `lp_version`.
- CI checks values the schema must reject or accept for `srs`, `lp_version`, `location_type`, H3, Geohash and `coordinate-decimal+lat-lon`, and whole payloads it must accept, covering every registered location type, `extensions`, empty optional fields and a deprecated `proof` object.
- A Dart script that verifies EIP-712 and EAS off-chain attestations ([`scripts/eip-verification/`](scripts/eip-verification/)).
- Versioned documentation: each release is published in its own folder, with a version selector.

### Changed

- Signing is optional. A Location Record can be unsigned, and the docs no longer imply that a signature or a stamp is required.
- Doc examples use snake_case field names, integer `event_timestamp` values and the current `lp_version`. CI validates them against the schema, checks that the examples marked invalid are rejected, and fails on an example that is not valid JSON.
- The `srs` schema no longer sets `"format": "uri"`. Its pattern alone decides what is accepted, so validators that check formats and those that do not give the same result.
- `event_timestamp` accepts `0`, so an attestation field with no value validates as decoded.
- `stamp_type` and `stamp` accept empty strings, as an attestation schema that includes them writes when a record has no stamp.
- Strings are written to the EAS schema as given. 0.2.0's serialization rules forbade leading and trailing whitespace. Writers should still avoid it, but must not trim or alter a string.
- A writer that turns an object into a JSON string value, such as `attributes`, should use RFC 8785 form, so the same data gives the same string. The `attributes` examples are now in that form.
- The schema says what it checks: the structure the protocol relies on, not every rule of GeoJSON, WKT, H3 or Geohash, which values must still follow.
- The versioning policy states how 0.x releases are versioned, and when deprecated fields are removed.

### Fixed

- The Solidity examples compile against the EAS contracts (solc 0.8.28, `eas-contracts` 1.9.0). The verifier no longer accepts an unknown UID, and it checks the schema, revocation and expiry.
- The EAS SDK example passes `time` and `refUID`, which `signOffchainAttestation` requires.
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

[0.3.1]: https://github.com/DecentralizedGeo/location-protocol-spec/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/DecentralizedGeo/location-protocol-spec/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/DecentralizedGeo/location-protocol-spec/compare/v0.2.0-rc.1...v0.2.0
[0.2.0-rc.1]: https://github.com/DecentralizedGeo/location-protocol-spec/compare/0.1.0...v0.2.0-rc.1
[0.1.0]: https://github.com/DecentralizedGeo/location-protocol-spec/releases/tag/0.1.0
