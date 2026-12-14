To ensure consistent and interoperable implementations, Location Protocol payloads must be encoded and serialized according to strict, deterministic rules. This guide provides the technical requirements for encoding, serialization, and verification, enabling developers to produce byte-for-byte identical outputs for any given payload.

### Serialization Requirements

Deterministic serialization is critical for ensuring that a payload's hash and signature can be independently and reliably verified. All implementations must adhere to the following rules to produce a canonical binary representation.

**Field Ordering**
The bytes that are hashed and signed are CBOR, so CBOR's rules govern map key order. Map keys are ordered by the deterministic encoding rules of [RFC 8949 §4.2.1](https://www.rfc-editor.org/rfc/rfc8949#section-4.2.1): bytewise-lexicographic comparison of the encoded keys. This applies to the top-level payload object and any nested objects within it. Implementations MUST rely on a CBOR library's canonical/deterministic mode rather than pre-sorting JSON text.

The canonical JSON rendering described in step 2 ([RFC 8785](https://www.rfc-editor.org/rfc/rfc8785), which sorts member names by their UTF-16 code units) is used only where a JSON string is needed, such as the `location` string in the field-level EAS schema. The payload hash is computed over CBOR bytes, never over JSON text, and the two key orders can differ (see the worked example).

**Deterministic Encoding**
The goal of serialization is to produce an identical binary output from any implementation given the same logical input. Common sources of non-determinism must be eliminated:

- **JSON Formatting**: A JSON string this specification derives from the payload (step 2), such as the EAS `location` field, MUST be the RFC 8785 canonical form, which has no insignificant whitespace and fixes how numbers and strings are written. When a writer turns an object into a JSON string value, such as `attributes`, it SHOULD use RFC 8785 form, so that the same data gives the same string. Encoders treat such a string as opaque and encode it as given. Whitespace is irrelevant to the CBOR encoding itself, which is built from the parsed data, not the JSON text.
- **Strings**: Encoders MUST encode each string exactly as given, without trimming or normalizing it, because any change alters the hash. Writers SHOULD NOT add leading or trailing whitespace.
- **Whole Numbers**: JSON does not distinguish `45` from `45.0`, and languages parse them differently: JavaScript has one number type, while Python, Rust and Go keep `45.0` as a float. CBOR does distinguish them, so without a rule the same payload would encode differently in different languages. Encoders MUST therefore encode every number whose value is a whole number with magnitude at most 2<sup>53</sup> − 1 (9007199254740991) as a CBOR integer (major type 0 or 1), whatever its type in the encoder's language. For example, `45.0` encodes as `0x182d`, the same as `45`, and `-0.0` encodes as the integer `0` (`0x00`). Every other number is encoded as a float in the shortest form that represents it exactly (see step 3), including whole numbers of larger magnitude such as `1e16`. This applies whatever type holds the number: an integer above 2<sup>53</sup> − 1 is encoded as a float, and an integer that no float represents exactly, such as 2<sup>53</sup> + 1, MUST NOT appear in a payload. A JSON number above 2<sup>53</sup> − 1 is read as the nearest double, as JavaScript and RFC 8785 do, so `1152921504606847000` is 2<sup>60</sup>; the MUST NOT applies to the integer a writer holds before writing JSON. This is a numeric reduction rule of the kind [RFC 8949 §4.2.2](https://www.rfc-editor.org/rfc/rfc8949#section-4.2.2) leaves to applications. Many CBOR libraries do not apply it by default (Python's `cbor2` encodes `45.0` as a float), so encoders may need to convert such values to integers before encoding. The [test vectors](#test-vectors) include a case for it.

**Payload Size Constraints**
The Location Protocol does not define a mandatory maximum payload size. However, developers should consider the constraints of the target environment:

- **Resource-Constrained Devices**: For IoT or embedded devices, smaller payloads (e.g., under 2 KB) are recommended to minimize memory and processing overhead.
- **On-Chain Applications**: When payloads are used in blockchain attestations (e.g., with EAS), size directly impacts transaction costs. For large data like media files, it is best practice to store the data off-chain (e.g., on IPFS) and include only the Content Identifier (CID) in the payload.

### Encoding Procedures

The encoding process transforms the logical JSON payload into a verifiable, transport-safe format. This is achieved through a multi-step pipeline.

```mermaid
graph TD
    A[1: Construct JSON Payload] --> B[2: Canonical JSON String<br/>for JSON-string contexts];
    A --> C[3: Encode to Deterministic CBOR];
    C --> D[4: Encode to Base64url];
    subgraph For EAS Attestations
        E[5: EAS Schema Encode];
    end
    B -.-> E;
    D -.-> E;
```

1. **Construct JSON Payload**: Create the Location Payload as a standard JSON object according to the protocol's data model specification.
2. **Create Canonical JSON String**: Where a JSON string is required (for example, the `location` value in the field-level EAS schema), implementations MUST produce it with the JSON Canonicalization Scheme (JCS), [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785). JCS removes all insignificant whitespace, sorts object members by the UTF-16 code units of their names at every level, writes numbers as ECMAScript does (`1e-7`, not `1e-07`; `45`, not `45.0`), and escapes only the characters that JSON requires. Sorting keys with a general-purpose JSON library is not enough: libraries differ in how they write numbers and in how they order non-ASCII keys, so they can produce different strings for the same value. Use an RFC 8785 library, such as `canonicalize` for JavaScript. JCS treats every number as an IEEE 754 double, so an integer above 2<sup>53</sup> − 1 is written as the double it equals (2<sup>60</sup> is `1152921504606847000`). This string is not the input to step 3 and is never hashed as the payload.
3. **Encode to Deterministic CBOR**: Encode the payload data item (the JSON object, as a CBOR map) into a binary format using the Concise Binary Object Representation (CBOR), following the Core Deterministic Encoding Requirements of [RFC 8949](https://www.rfc-editor.org/rfc/rfc8949#section-4.2). Implementations must use a deterministic encoding to ensure a single, valid encoding for any given data item. Numbers follow the [whole-number rule](#serialization-requirements) above: whole numbers of magnitude at most 2<sup>53</sup> − 1 are integers, and other numbers use the shortest float width (half, single or double) that represents them exactly. Do not CBOR-encode the JSON text from step 2, which would produce a CBOR text string rather than a map.
4. **Encode to Base64url**: The resulting binary CBOR data is encoded into a Base64url string without padding, as defined in [RFC 4648 §5](https://www.rfc-editor.org/rfc/rfc4648#section-5). This step ensures the binary data can be safely transmitted within text-based formats like JSON or URLs. It is a transport encoding only: the hash is computed over the CBOR bytes, not over the Base64url string.
5. **EAS Schema Encoding**: When creating an on-chain attestation with the Ethereum Attestation Service (EAS), the payload data must be further encoded to match the registered EAS schema. The EAS SDK's `SchemaEncoder` packs the payload fields according to their defined types (e.g., `string`, `bytes32`, `uint256`), producing a final `bytes` object for the attestation's `data` field.

### Verification Procedures

Signing is optional, and a signed Location Record is verified with the signature scheme that signed it. What that scheme signs depends on how the record is carried, so this section first defines the payload hash, then says which bytes a signature covers in each case.

#### Payload Hashing

A cryptographic hash serves as a unique and fixed-size fingerprint of the payload.

- **Procedure**: The hash is generated from the deterministic CBOR binary data (result of Step 3 in the encoding process).
- **Algorithm**: SHA-256, following [NIST best practices](https://csrc.nist.gov/projects/hash-functions).

```text
payload_hash = SHA256(deterministic_cbor(payload))
```

#### What a Signature Covers

A [digital signature](../introduction/core-concepts.md) covers the bytes that its signature scheme defines. A Location Protocol payload is signed in one of these ways:

| How the record is carried | What is signed | How it is verified |
| --- | --- | --- |
| **Payload signature**: the payload as CBOR bytes or a Base64url string, with a signature alongside it | The 32-byte payload hash | [Verifying a payload signature](#verifying-a-payload-signature), below |
| **EAS attestation, field-level schema** (the [reference schema](../appendices/eas-integration.md#schema-registration)) | Off-chain: the EIP-712 digest of the attestation message, whose `data` holds the payload fields ABI-encoded by the EAS schema. On-chain: the attester's transaction. No CBOR and no payload hash are involved. | [Verifying an Off-chain Attestation](../appendices/eas-integration.md#verifying-an-off-chain-attestation), or a lookup on the EAS contract |
| **EAS attestation, single-payload schema** (`string locationPayload`) | As for the field-level schema. Because `data` holds the payload's Base64url string, the signature also covers the canonical CBOR bytes. | As for the field-level schema; the payload hash can then be recomputed from the decoded bytes |

A field-level EAS attestation does not carry the payload's CBOR bytes, and its signature does not cover the payload hash. A verifier MUST verify it as an EAS attestation, and MUST NOT treat a payload hash computed from its decoded fields as signed. An application that needs a signature over the payload hash, for example to verify the same signature outside EAS, uses a payload signature or the single-payload schema.

EIP-712, which EAS uses, computes its own Keccak-256 digest over the attestation message. That digest is defined by the attestation layer (for EAS, see [Off-chain Attestations](../appendices/eas-integration.md#off-chain-attestations)), not by Location Protocol payload hashing.

#### Verifying a Payload Signature

For a payload signature, the payload hash is the message that the signature scheme signs. The signer signs these 32 bytes with their private key; a scheme that hashes its input again, such as Ed25519 or Ethereum's `personal_sign` (EIP-191), does so over these 32 bytes. The choice of scheme, and how the signature and the signer's public key or address travel with the payload, are defined by the application, not by this specification.

1. The verifier recomputes the payload hash. If it received the CBOR bytes or their Base64url string, it hashes those bytes. If it received the payload as JSON, it first encodes it as in step 3.
2. The verifier checks the signature against the recomputed hash with the signer's public key (or address), using the verification algorithm of the signature scheme, such as ECDSA. It obtains that key or address from a source it trusts, not from the record itself.
3. If the signature verifies, the payload has not changed since it was signed, and it was signed with the private key that matches that public key. As for any [digital signature](../introduction/core-concepts.md), this does not establish who holds the key or whether the location claim is true.

### Code Snippets and Examples

This example illustrates the end-to-end encoding and hashing process using a GeoJSON location.

**1. Initial JSON Payload**

```json
{
  "lp_version": "0.3.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson-point",
  "location": {
    "type": "Point",
    "coordinates": [-103.771556, 44.967243]
  },
  "event_timestamp": 1750893480
}
```

**2. Canonical JSON String (RFC 8785; shown formatted here for readability, but compact with no whitespace in use)**

```json
{
  "event_timestamp": 1750893480,
  "location": { "coordinates": [-103.771556, 44.967243], "type": "Point" },
  "location_type": "geojson-point",
  "lp_version": "0.3.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
}
```

**3. Deterministic CBOR Representation (as hex)**

The CBOR map keys are in RFC 8949 deterministic order (shorter encoded keys first: `srs`, `location`, `lp_version`, `location_type`, `event_timestamp`), which differs from the order of the RFC 8785 rendering in step 2 (alphabetical, for these ASCII keys).

```
a563737273782c687474703a2f2f7777772e6f70656e6769732e6e65742f6465662f6372732f4f47432f312e332f4352533834686c6f636174696f6ea2647479706565506f696e746b636f6f7264696e6174657382fbc059f1612c6ac216fb40467bce9e5e24796a6c705f76657273696f6e65302e332e306d6c6f636174696f6e5f747970656d67656f6a736f6e2d706f696e746f6576656e745f74696d657374616d701a685c83a8
```

**4. Base64url-Encoded CBOR (unpadded)**

```
pWNzcnN4LGh0dHA6Ly93d3cub3Blbmdpcy5uZXQvZGVmL2Nycy9PR0MvMS4zL0NSUzg0aGxvY2F0aW9uomR0eXBlZVBvaW50a2Nvb3JkaW5hdGVzgvvAWfFhLGrCFvtARnvOnl4keWpscF92ZXJzaW9uZTAuMy4wbWxvY2F0aW9uX3R5cGVtZ2VvanNvbi1wb2ludG9ldmVudF90aW1lc3RhbXAaaFyDqA
```

**5. Hashed Payload (SHA-256 of CBOR bytes)**

```
d296a14a894e175f80990ac78725413b5a74e1e584590cd3a363bd7f3ebd82f9
```

### Test Vectors

A set of golden test vectors is published in the [`test-vectors/`](https://github.com/DecentralizedGeo/location-protocol-spec/tree/v0.3.0/test-vectors) directory of the specification repository. Each vector gives a payload together with its expected canonical JSON, CBOR hex, Base64url string, and SHA-256 hash. Implementers can use them to confirm byte-for-byte conformance with the pipeline above.

### Extensibility and Custom Fields

The protocol is designed to be extensible with custom fields. The serialization rules ensure forward compatibility.

- **Handling Custom Fields**: Any additional fields, whether standard extensions or user-defined, are encoded like any other field and take part in the deterministic key ordering of step 3 (and in the RFC 8785 member ordering of step 2, wherever a canonical JSON string is produced).
- **Interoperability**: Implementations that do not recognize a custom field can still correctly serialize and verify the payload, as the rules apply universally. To promote wider adoption, new fields should be proposed and documented via the official extensibility framework.

---

[:material-arrow-left: Back to Implementation Overview](index.md){ .md-button .md-button--primary }
