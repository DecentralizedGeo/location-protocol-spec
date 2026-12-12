To ensure consistent and interoperable implementations, Location Protocol payloads must be encoded and serialized according to strict, deterministic rules. This guide provides the technical requirements for encoding, serialization, and verification, enabling developers to produce byte-for-byte identical outputs for any given payload.

### Serialization Requirements

Deterministic serialization is critical for ensuring that a payload's hash and signature can be independently and reliably verified. All implementations must adhere to the following rules to produce a canonical binary representation.

**Field Ordering**
The bytes that are hashed and signed are CBOR, so CBOR's rules govern map key order. Map keys are ordered by the deterministic encoding rules of [RFC 8949 §4.2.1](https://www.rfc-editor.org/rfc/rfc8949#section-4.2.1): bytewise-lexicographic comparison of the encoded keys. This applies to the top-level payload object and any nested objects within it. Implementations MUST rely on a CBOR library's canonical/deterministic mode rather than pre-sorting JSON text.

The canonical JSON rendering described in step 2 (keys sorted alphabetically) is used only where a JSON string is needed, such as the `location` string in the field-level EAS schema. Hashes and signatures are computed over CBOR bytes, never over JSON text, and the two key orders can differ (see the worked example).

**Deterministic Encoding**
The goal of serialization is to produce an identical binary output from any implementation given the same logical input. Common sources of non-determinism must be eliminated:

- **JSON Formatting**: Wherever a JSON string is produced (step 2), it must be compact, with no insignificant whitespace (e.g., newlines or extra spaces between keys, values, and separators). Whitespace is irrelevant to the CBOR encoding itself, which is built from the parsed data, not the JSON text.
- **String and Number Purity**: String values must not contain leading or trailing whitespace. Numeric values should use a standard representation without leading zeros (e.g., `0.5` not `0.50` or `.5`).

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
2. **Create Canonical JSON String**: Where a JSON string is required (for example, the `location` value in the field-level EAS schema, or for display), convert the JSON value into a compact, canonical string. This involves sorting all keys alphabetically at every level and removing all insignificant whitespace. This string is not the input to step 3 and is never hashed as the payload.
3. **Encode to Deterministic CBOR**: Encode the payload data item (the JSON object, as a CBOR map) into a binary format using the Concise Binary Object Representation (CBOR), following the Core Deterministic Encoding Requirements of [RFC 8949](https://www.rfc-editor.org/rfc/rfc8949#section-4.2). Implementations must use a deterministic encoding to ensure a single, valid encoding for any given data item. Do not CBOR-encode the JSON text from step 2, which would produce a CBOR text string rather than a map.
4. **Encode to Base64url**: The resulting binary CBOR data is encoded into a Base64url string without padding, as defined in [RFC 4648 §5](https://www.rfc-editor.org/rfc/rfc4648#section-5). This step ensures the binary data can be safely transmitted within text-based formats like JSON or URLs. It is a transport encoding only: the hash is computed over the CBOR bytes, not over the Base64url string.
5. **EAS Schema Encoding**: When creating an on-chain attestation with the Ethereum Attestation Service (EAS), the payload data must be further encoded to match the registered EAS schema. The EAS SDK's `SchemaEncoder` packs the payload fields according to their defined types (e.g., `string`, `bytes32`, `uint256`), producing a final `bytes` object for the attestation's `data` field.

### Verification Procedures

Payload integrity and authenticity are verified using cryptographic hashing and digital signatures. This process allows any third party to confirm that a payload has not been tampered with and originated from the claimed attester.

**Payload Hashing**
A cryptographic hash serves as a unique and fixed-size fingerprint of the payload.

- **Procedure**: The hash is generated from the deterministic CBOR binary data (result of Step 3 in the encoding process).
- **Algorithm**: SHA-256, following [NIST best practices](https://csrc.nist.gov/projects/hash-functions). Signature schemes layered on top, such as EAS/EIP-712, may internally use their own digest (Keccak-256); that is defined by the attestation layer (for EAS, see [Off-chain Attestations](../appendices/eas-integration.md#off-chain-attestations)), not by Location Protocol payload hashing.

> **Pseudocode: Hashing** > `payload_hash = SHA256(canonical_cbor_payload)`

**Digital Signatures**
A digital signature provides proof of origin and integrity. It binds the identity of the signer to a specific payload hash.

- **Signature Generation**: The signer uses their private key to sign the payload hash (not the full payload). This is a standard, efficient practice.
- **Verification**: A verifier can use the signer's public key to confirm that the signature corresponds to the hash of the received payload.

1. The verifier independently re-calculates the payload hash from the received payload using the specified serialization and hashing rules.
2. The verifier checks the signature against the re-calculated hash using the signer's public key (or address) and the verification algorithm of the signature scheme in use, such as ECDSA.
3. If the signature verifies, the payload is considered authentic and its integrity is verified.

### Code Snippets and Examples

This example illustrates the end-to-end encoding and hashing process using a GeoJSON location.

**1. Initial JSON Payload**

```json
{
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson-point",
  "location": {
    "type": "Point",
    "coordinates": [-103.771556, 44.967243]
  },
  "event_timestamp": 1750893480
}
```

**2. Canonical JSON String (keys sorted alphabetically; shown formatted here for readability, but compact with no whitespace in use)**

```json
{
  "event_timestamp": 1750893480,
  "location": { "coordinates": [-103.771556, 44.967243], "type": "Point" },
  "location_type": "geojson-point",
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
}
```

**3. Deterministic CBOR Representation (as hex)**

The CBOR map keys are in RFC 8949 deterministic order (shorter encoded keys first: `srs`, `location`, `lp_version`, `location_type`, `event_timestamp`), which differs from the alphabetical order of the JSON rendering in step 2.

```
a563737273782c687474703a2f2f7777772e6f70656e6769732e6e65742f6465662f6372732f4f47432f312e332f4352533834686c6f636174696f6ea2647479706565506f696e746b636f6f7264696e6174657382fbc059f1612c6ac216fb40467bce9e5e24796a6c705f76657273696f6e65312e302e306d6c6f636174696f6e5f747970656d67656f6a736f6e2d706f696e746f6576656e745f74696d657374616d701a685c83a8
```

**4. Base64url-Encoded CBOR (unpadded)**

```
pWNzcnN4LGh0dHA6Ly93d3cub3Blbmdpcy5uZXQvZGVmL2Nycy9PR0MvMS4zL0NSUzg0aGxvY2F0aW9uomR0eXBlZVBvaW50a2Nvb3JkaW5hdGVzgvvAWfFhLGrCFvtARnvOnl4keWpscF92ZXJzaW9uZTEuMC4wbWxvY2F0aW9uX3R5cGVtZ2VvanNvbi1wb2ludG9ldmVudF90aW1lc3RhbXAaaFyDqA
```

**5. Hashed Payload (SHA-256 of CBOR bytes)**

```
a006a832451386d371c4ceb2e562fda575d9e137efb574cadef1162ff2f92202
```

### Test Vectors

A set of golden test vectors is published in the [`test-vectors/`](https://github.com/DecentralizedGeo/location-protocol-spec/tree/main/test-vectors) directory of the specification repository. Each vector gives a payload together with its expected canonical JSON, CBOR hex, Base64url string, and SHA-256 hash. Implementers can use them to confirm byte-for-byte conformance with the pipeline above.

### Extensibility and Custom Fields

The protocol is designed to be extensible with custom fields. The serialization rules ensure forward compatibility.

- **Handling Custom Fields**: Any additional fields, whether standard extensions or user-defined, are encoded like any other field and take part in the deterministic key ordering of step 3 (and in the alphabetical sorting of step 2, wherever a canonical JSON string is produced).
- **Interoperability**: Implementations that do not recognize a custom field can still correctly serialize and verify the payload, as the rules apply universally. To promote wider adoption, new fields should be proposed and documented via the official extensibility framework.

---

[:material-arrow-left: Back to Implementation Overview](index.md){ .md-button .md-button--primary }
