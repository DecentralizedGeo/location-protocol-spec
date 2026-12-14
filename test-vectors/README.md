# Location Protocol Encoding Test Vectors

Golden vectors for SDK authors and other implementers. A conformant implementation must reproduce `cbor_hex`, `base64url` and `sha256` **byte for byte** from `payload`, following the pipeline in [Encoding Procedures](../docs/spec-page/implementation/encoding.md): payload JSON, CBOR map (RFC 8949 Core Deterministic Encoding), unpadded Base64url (RFC 4648 section 5), SHA-256.

The hash is computed over the **CBOR bytes**, not over the Base64url string.

## Format

`encoding.json` holds a `description`, an `encoding` object naming the CBOR, Base64url and hash rules, and a `vectors` array. Each vector has:

| Field | Meaning |
| --- | --- |
| `id` | Unique kebab-case identifier |
| `description` | What the vector exercises |
| `payload` | The input payload (valid against `json-schema/schema.json`) |
| `canonical_json` | RFC 8785 (JCS) rendering of the payload (step 2 of the pipeline; never hashed) |
| `cbor_hex` | Deterministic CBOR encoding of `payload`, lower-case hex |
| `base64url` | Unpadded Base64url of the CBOR bytes |
| `sha256` | Lower-case hex SHA-256 of the CBOR bytes |

## Consuming the vectors

```
for v in load("encoding.json").vectors:
    cbor = deterministic_cbor_encode(v.payload)      # RFC 8949 section 4.2
    assert hex(cbor) == v.cbor_hex
    assert base64url_nopad(cbor) == v.base64url
    assert hex(sha256(cbor)) == v.sha256             # over CBOR bytes, not base64url
    assert jcs(v.payload) == v.canonical_json        # RFC 8785; only where a JSON string is needed
```

Decoding `cbor_hex` should also give back `payload`. Compare numbers by value after decoding.

### Numbers

RFC 8949 section 4.2.1 requires the shortest form: integers use the smallest CBOR width, and floats use the shortest IEEE 754 width (half, single or double) that represents the value exactly. For example `0.5` is a half-precision float (`f93800`) and `-74.006` is a double. Many libraries do not do this by default. The vectors were cross-checked with Python `cbor2` (`canonical=True`) and JavaScript `cborg` 7 (`rfc8949EncodeOptions`); `cbor-x` with default options does not sort keys, emits doubles where a shorter float is exact, and encodes integers above 2^32 as doubles unless given a `BigInt`.

Whole numbers follow the whole-number rule of the [encoding procedures](../docs/spec-page/implementation/encoding.md#serialization-requirements): a number whose value is a whole number of magnitude at most 2^53 − 1 is a CBOR integer, even if the payload writes it as a float. The vector `whole-number-floats` writes `-104.0`, `45.0`, `1750893480.0`, `9007199254740991.0` and `-0.0`, all of which encode as integers, and `1e16`, which is above the limit and stays a float. The vector `whole-number-large-integer` writes `1152921504606846976` (2^60) as an integer; it is above the limit, so it encodes as a float even where the language holds it as an integer. A JavaScript encoder gets this behaviour from its number type; Python's `cbor2` encodes `45.0` as a float, so convert such values with `int()` first, and convert integers above the limit with `float()`. The validator also checks that no vector's CBOR holds a float that the rule makes an integer.

`canonical_json` follows RFC 8785, which writes numbers as ECMAScript does. The vector `canonical-json-number-forms` holds values that a general-purpose JSON library writes differently (`1e-7` and `0.000001`, where Python's `json` writes `1e-07` and `1e-06`), and `canonical-json-astral-keys` holds keys whose RFC 8785 order (by UTF-16 code unit) differs from code point order. The `canonical_json` values were cross-checked with JavaScript `JSON.stringify` on recursively key-sorted objects.

## Generation and checking

- `scripts/generate_test_vectors.py` writes `encoding.json`; `--check` fails if the committed file differs from what the generator produces. Every vector's `lp_version` is the spec version from the `VERSION` file at the repository root, so the vectors' bytes and hashes change with each version.
- `scripts/sync_lp_version.py` brings every `lp_version` example in the README, the docs and the schema in line with `VERSION`, regenerates `encoding.json`, and updates the CBOR, Base64url and SHA-256 values quoted in `encoding.md` and `examples.md`. After changing `VERSION`, run it once; `--check` fails CI if anything is out of step.
- `scripts/validate_test_vectors.py` is an independent checker. It validates each payload against the schema, re-derives CBOR, Base64url, SHA-256 and canonical JSON (with its own RFC 8785 implementation, which it first checks against known ECMAScript outputs), checks ids, and cross-checks the worked examples in `encoding.md` and `examples.md` against their vectors. It also runs a short list of must-reject payloads (H3 values with a `9`/`a`/`b` prefix, wrong length or uppercase, geohashes that are empty, 14 characters, uppercase or contain an invalid letter, `srs` values that are not an HTTP(S) URI or a URN, such as `EPSG:4326`, `lp_version` values that are not a SemVer `major.minor.patch` version with an optional pre-release suffix (leading zeros, empty pre-release identifiers, build metadata, non-ASCII digits), any of these with a trailing newline, and `coordinate-decimal+lat-lon` values that are not an array of two numbers), so loosening those schema patterns fails CI. Must-accept lists for `lp_version` (releases and pre-releases such as `0.3.0-rc.1`) and for `srs` (both OGC forms and a non-OGC registry URI) fails CI if the pattern is tightened to OGC identifiers only.

Both run in CI. Locally: `pip install "jsonschema>=4.26,<5" "cbor2>=6.3,<7"`, then run the scripts from the repository root.

## Not covered

- **Signing.** Signatures and signing schemes are out of scope; the vectors stop at the payload hash.
- **EAS schema encoding.** Mapping a payload into an EAS attestation (ABI encoding, schema UIDs) is not tested here.
