This guide provides practical code examples and implementation patterns for developers integrating the Location Protocol. The snippets cover the full lifecycle, from creating a payload to verifying an attestation, and are provided in JavaScript/TypeScript, Python, and Solidity to accelerate adoption.

## Payload Creation Examples

A `LocationPayload` is a structured JSON object containing location information. Before encoding and attestation, you must construct and validate this object.

### JavaScript/TypeScript

This example demonstrates creating a basic payload object and performing a simple validation check in TypeScript.

```typescript
// Define the structure of a Location Protocol Payload
interface LocationPayload {
  lp_version: string;
  srs: string;
  location_type: string;
  location: any;
  event_timestamp?: number; // Optional field: Unix timestamp, seconds since epoch
  media_data?: string; // Optional field for CIDs
  media_type?: string; // Optional field for MIME types
}

// Create a new payload instance
const payload: LocationPayload = {
  lp_version: "0.3.0",
  srs: "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  location_type: "coordinate-decimal+lon-lat",
  location: [-74.006, 40.7128], // [longitude, latitude]
  event_timestamp: Math.floor(Date.now() / 1000),
};

// Basic validation function
function validatePayload(p: LocationPayload): boolean {
  if (!p.lp_version || !p.srs || !p.location_type || !p.location) {
    console.error("Validation Error: Missing required fields.");
    return false;
  }
  console.log("Payload structure is valid.");
  return true;
}

// Assert validation passes
const isValid = validatePayload(payload);
console.assert(isValid, "Payload should be valid");
```

### Python

This Python example builds an equivalent payload using a dictionary and includes a validation function.

```python
import json
from datetime import datetime, timezone

# Create a payload as a Python dictionary
payload = {
    "lp_version": "0.3.0",
    "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
    "location_type": "coordinate-decimal+lon-lat",
    "location": [-74.0060, 40.7128],
    "event_timestamp": int(datetime.now(timezone.utc).timestamp())
}

# Basic validation function
def validate_payload(p: dict) -> bool:
    """Checks for the presence of required fields in the payload."""
    required_fields = ["lp_version", "srs", "location_type", "location"]
    if not all(field in p for field in required_fields):
        print("Validation Error: Missing one or more required fields.")
        return False
    print("Payload structure is valid.")
    return True

# Assert validation passes
is_valid = validate_payload(payload)
assert is_valid, "Payload should be valid"

# Print the JSON representation
print(json.dumps(payload, indent=2))
```

## Encoding and Decoding

Location Protocol payloads are encoded for efficient and deterministic transport, especially for on-chain use. The standard encoding process is:

1. Encode the payload as deterministic CBOR ([RFC 8949](https://www.rfc-editor.org/rfc/rfc8949#section-4.2)).
2. Encode the CBOR bytes as unpadded Base64url ([RFC 4648 §5](https://www.rfc-editor.org/rfc/rfc4648#section-5)).

### JavaScript/TypeScript (Node.js)

This example uses the `cborg` and built-in `Buffer` modules. `rfc8949EncodeOptions` turns on the deterministic encoding the protocol requires: map keys in RFC 8949 order and the shortest float form. It needs `cborg` 7.0.0 or later (`npm install cborg@^7`); earlier versions write some floats wider than the shortest form. Many CBOR libraries, including `cbor-x`, do not do this by default.

```typescript
import { encode, decode, rfc8949EncodeOptions } from "cborg";
import assert from "node:assert";

// Payload from the previous example
const payload = {
  lp_version: "0.3.0",
  srs: "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  location_type: "coordinate-decimal+lon-lat",
  location: [-74.006, 40.7128],
};

// 1. Encode payload to deterministic CBOR
const cborData = encode(payload, rfc8949EncodeOptions);

// 2. Encode CBOR to Base64url
const encodedPayload = Buffer.from(cborData).toString("base64url");
console.log("Encoded Payload:", encodedPayload);

// --- Decoding ---
// 1. Decode Base64url to CBOR
const decodedCbor = Buffer.from(encodedPayload, "base64url");

// 2. Decode CBOR to JSON object
const decodedPayload = decode(decodedCbor);
console.log("Decoded Payload:", decodedPayload);

// Assert that the round trip was successful. deepStrictEqual ignores key
// order: decoding returns the keys in RFC 8949 order, not the order written.
assert.deepStrictEqual(decodedPayload, payload, "Decoded payload must match original");
```

### Python

This example uses the `cbor2` and `base64` libraries.

```python
import cbor2
import base64
import json

payload = {
    "lp_version": "0.3.0",
    "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
    "location_type": "coordinate-decimal+lon-lat",
    "location": [-74.0060, 40.7128]
}

def whole_numbers(value):
    """Apply the whole-number rule: 45.0 -> 45, -0.0 -> 0 (up to 2**53 - 1),
    and larger integers -> float."""
    if isinstance(value, float) and value.is_integer() and abs(value) <= 2**53 - 1:
        return int(value)
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) > 2**53 - 1:
        if int(float(value)) != value:
            raise ValueError(f"{value} has no exact float form")
        return float(value)
    if isinstance(value, dict):
        return {k: whole_numbers(v) for k, v in value.items()}
    if isinstance(value, list):
        return [whole_numbers(v) for v in value]
    return value

def read_json(text):
    """Read payload JSON text as JavaScript does: a number above 2**53 - 1
    is the nearest double, so 1152921504606847000 reads as 2**60."""
    return json.loads(
        text, parse_int=lambda s: int(s) if abs(int(s)) <= 2**53 - 1 else float(s)
    )

# 1. Encode payload to CBOR
# Use canonical=True for deterministic output. cbor2 encodes 45.0 as a
# float, so apply the whole-number rule first.
cbor_data = cbor2.dumps(whole_numbers(payload), canonical=True)

# 2. Encode CBOR to Base64url
# Standard base64 uses '+' and '/', urlsafe uses '-' and '_'
encoded_payload = base64.urlsafe_b64encode(cbor_data).rstrip(b'=').decode('utf-8')
print(f"Encoded Payload: {encoded_payload}")


# --- Decoding ---
# 1. Decode Base64url to CBOR
# Add padding back if it was stripped
padding = '=' * (-len(encoded_payload) % 4)
decoded_cbor = base64.urlsafe_b64decode(encoded_payload + padding)

# 2. Decode CBOR to Python object
decoded_payload = cbor2.loads(decoded_cbor)
print(f"Decoded Payload: {decoded_payload}")

# Assert that the round trip was successful
assert payload == decoded_payload, "Decoded payload must match original"
```

## Attestation Submission

Once encoded, the payload can be submitted as an attestation. The Ethereum Attestation Service (EAS) is the reference implementation for this process.

### EAS SDK (JavaScript/TypeScript)

The EAS SDK simplifies interaction with the EAS smart contracts. This example demonstrates creating an off-chain attestation, which is signed but not submitted on-chain. See [Off-chain Attestations](../appendices/eas-integration.md#off-chain-attestations) for its structure and how to verify it.

It uses the single-payload schema (`string locationPayload`), which is the alternative to the field-level [reference schema](../appendices/eas-integration.md#schema-registration). The Solidity example below uses the same single-payload form.

```typescript
import {
  EAS,
  SchemaEncoder,
  ZERO_BYTES32,
} from "@ethereum-attestation-service/eas-sdk";
import { ethers } from "ethers";

// --- Prerequisites ---
// 1. Configure EAS
const EAS_CONTRACT_ADDRESS = "0x..."; // EAS contract address on your target network
const eas = new EAS(EAS_CONTRACT_ADDRESS);

// 2. Connect a signer (e.g., from a browser wallet or private key)
const provider = new ethers.JsonRpcProvider(
  "https://sepolia.infura.io/v3/YOUR_API_KEY"
);
const signer = new ethers.Wallet("YOUR_PRIVATE_KEY", provider);
eas.connect(signer);

// 3. Define the schema for the Location Protocol payload
const schemaEncoder = new SchemaEncoder("string locationPayload");
const schemaUID = "0x..."; // UID of your registered schema

// --- Create Attestation ---
async function createLocationAttestation(encodedPayload: string) {
  const offchain = await eas.getOffchain();

  const attestationData = {
    recipient: ethers.ZeroAddress, // Or a specific recipient
    time: BigInt(Math.floor(Date.now() / 1000)), // Creation time, in seconds
    expirationTime: 0n, // No expiration
    revocable: true, // Only if the schema is revocable
    refUID: ZERO_BYTES32, // No related attestation
    schema: schemaUID,
    data: schemaEncoder.encodeData([
      { name: "locationPayload", value: encodedPayload, type: "string" },
    ]),
  };

  try {
    const signedOffchainAttestation = await offchain.signOffchainAttestation(
      attestationData,
      signer
    );
    console.log("Signed Off-chain Attestation:", signedOffchainAttestation);

    // This signed attestation can now be shared or stored.
    // To make it publicly available, you can submit its hash to a timestamping service or an on-chain registry.

    return signedOffchainAttestation;
  } catch (error) {
    console.error("Error creating attestation:", error);
  }
}

// Encoded payload from the previous step
const encodedPayload =
  "pGNzcnN4LGh0dHA6Ly93d3cub3Blbmdpcy5uZXQvZGVmL2Nycy9PR0MvMS4zL0NSUzg0aGxvY2F0aW9ugvvAUoBiTdLxqvtARFs9B8hLXmpscF92ZXJzaW9uZTAuMy4wbWxvY2F0aW9uX3R5cGV4GmNvb3JkaW5hdGUtZGVjaW1hbCtsb24tbGF0";
createLocationAttestation(encodedPayload);
```

### Solidity Smart Contract

For use cases requiring on-chain logic, attestations can be created directly by calling the `IEAS.attest` function.

```solidity
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import { IEAS, AttestationRequest, AttestationRequestData } from "@ethereum-attestation-service/eas-contracts/contracts/IEAS.sol";
import { EMPTY_UID, NO_EXPIRATION_TIME } from "@ethereum-attestation-service/eas-contracts/contracts/Common.sol";

contract LocationAttestor {
    IEAS private immutable eas;
    bytes32 private immutable locationSchemaUID;

    event LocationAttested(address indexed attester, bytes32 uid);

    constructor(address _easAddress, bytes32 _schemaUID) {
        eas = IEAS(_easAddress);
        locationSchemaUID = _schemaUID;
    }

    /**
     * @notice Creates an on-chain attestation with a Location Protocol payload.
     * The attester recorded by EAS is this contract, not msg.sender.
     * @param recipient The address receiving the attestation.
     * @param encodedPayload The Base64url encoded location payload.
     * @return uid The UID of the newly created attestation.
     */
    function attestLocation(address recipient, string calldata encodedPayload) public returns (bytes32) {
        // ABI-encode the payload string as required by the schema
        bytes memory encodedData = abi.encode(encodedPayload);

        AttestationRequest memory request = AttestationRequest({
            schema: locationSchemaUID,
            data: AttestationRequestData({
                recipient: recipient,
                expirationTime: NO_EXPIRATION_TIME,
                revocable: true, // Only if the schema is revocable
                refUID: EMPTY_UID,
                data: encodedData,
                value: 0
            })
        });

        bytes32 uid = eas.attest(request);

        emit LocationAttested(msg.sender, uid);
        return uid;
    }
}
```

## Verification Patterns

Verification ensures a payload is structurally valid and confirms its associated attestation exists and is trusted.

### Local Payload Verification

This is the most common pattern. After receiving an attestation, you decode the payload and validate it against the official Location Protocol JSON Schema.

#### JavaScript/TypeScript (using AJV)

```typescript
import Ajv from "ajv";
import { decode } from "cborg";
import { Buffer } from "buffer";

const ajv = new Ajv();

// A simplified Location Protocol JSON Schema
const locationProtocolSchema = {
  type: "object",
  properties: {
    lp_version: { type: "string", pattern: "^(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)(-(0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)(\\.(0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*)?(?![\\s\\S])" },
    srs: { type: "string" },
    location_type: { type: "string" },
    location: {}, // Can be an array, object, or string depending on location_type
  },
  required: ["lp_version", "srs", "location_type", "location"],
};

const validate = ajv.compile(locationProtocolSchema);

function verifyPayload(encodedPayload: string): boolean {
  try {
    // 1. Decode from Base64url to CBOR, then to a JS object
    const decodedCbor = Buffer.from(encodedPayload, "base64url");
    const payload = decode(decodedCbor);

    // 2. Validate against the JSON schema
    const isValid = validate(payload);
    if (!isValid) {
      console.error("Schema validation failed:", validate.errors);
      return false;
    }

    console.log("Payload verified successfully against schema.");
    return true;
  } catch (error) {
    console.error("Verification failed:", error);
    return false;
  }
}

// Encoded payload from a trusted source
const encodedPayload =
  "pGNzcnN4LGh0dHA6Ly93d3cub3Blbmdpcy5uZXQvZGVmL2Nycy9PR0MvMS4zL0NSUzg0aGxvY2F0aW9ugvvAUoBiTdLxqvtARFs9B8hLXmpscF92ZXJzaW9uZTAuMy4wbWxvY2F0aW9uX3R5cGV4GmNvb3JkaW5hdGUtZGVjaW1hbCtsb24tbGF0";
const isVerified = verifyPayload(encodedPayload);
console.assert(isVerified, "Payload verification should succeed");
```

This simplified schema only checks the required base fields. For production use, validate against the full canonical schema, [`json-schema/schema.json`](../specification/schemas.md), instead.

### On-Chain Attestation Verification

Full on-chain payload validation is often too gas-intensive. Instead, smart contracts typically verify the _existence and validity_ of an attestation UID on the EAS contract. The off-chain application is still responsible for decoding and validating the payload content itself.

```solidity
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import { IEAS } from "@ethereum-attestation-service/eas-contracts/contracts/IEAS.sol";
import { Attestation, EMPTY_UID, NO_EXPIRATION_TIME } from "@ethereum-attestation-service/eas-contracts/contracts/Common.sol";

contract LocationVerifier {
    IEAS private immutable eas;
    bytes32 private immutable locationSchemaUID;

    constructor(address _easAddress, bytes32 _schemaUID) {
        eas = IEAS(_easAddress);
        locationSchemaUID = _schemaUID;
    }

    /**
     * @notice Checks that an attestation exists, uses the Location Protocol
     * schema, and is neither revoked nor expired.
     * @param attestationUID The UID of the attestation to check.
     */
    function isAttestationValid(bytes32 attestationUID) public view returns (bool) {
        // getAttestation does not revert for an unknown UID. It returns an
        // empty attestation, whose uid is zero.
        Attestation memory att = eas.getAttestation(attestationUID);
        return _isValid(att);
    }

    /**
     * @notice Checks that an attestation is valid and was made by a trusted attester.
     * @param attestationUID The UID of the attestation.
     * @param trustedAttester The address of the attester to verify against.
     */
    function isAttestationFromTrustedSource(bytes32 attestationUID, address trustedAttester) public view returns (bool) {
        Attestation memory att = eas.getAttestation(attestationUID);
        return _isValid(att) && att.attester == trustedAttester;
    }

    function _isValid(Attestation memory att) private view returns (bool) {
        return att.uid != EMPTY_UID
            && att.schema == locationSchemaUID
            && att.revocationTime == 0
            && (att.expirationTime == NO_EXPIRATION_TIME || att.expirationTime > block.timestamp);
    }
}
```

## Best Practices and Anti-Patterns

Following best practices ensures your implementation is secure, efficient, and interoperable.

| Category         | :white_check_mark: Best Practices (Do)                                                                                          | :x: Anti-Patterns (Don't)                                                                        |
| :--------------- | :------------------------------------------------------------------------------------------------------------------------------ | :----------------------------------------------------------------------------------------------- |
| **Payloads**     | Validate payloads against the JSON Schema before encoding and attesting.                                                        | Don't create attestations with unvalidated or malformed payloads.                                |
|                  | Use CIDs (Content Identifiers) in the `media_data` field to reference large files stored on IPFS or other decentralized storage. | Don't embed large binary data (e.g., images, videos) directly into the payload.                  |
| **Encoding**     | Use a library that supports canonical CBOR to ensure deterministic output.                                                      | Don't manually construct JSON strings, as this can lead to non-deterministic serialization.      |
| **Attestations** | Prefer off-chain attestations for cost-effectiveness, especially for high-frequency data.                                       | Don't create on-chain attestations for every location update unless required for on-chain logic. |
|                  | Pin the UID of the specific schema version you are targeting to avoid unexpected changes.                                       | Don't use a mutable schema tag (like `latest`) in a production environment.                      |
| **Security**     | Securely manage the private keys used for signing attestations using hardware wallets or secure enclaves.                       | Don't hardcode private keys or expose them in client-side applications.                          |
| **Verification** | Verify the attester's address against a list of trusted sources before accepting an attestation's claims.                       | Don't blindly trust any attestation found on-chain without verifying its origin and content.     |

---

[:material-arrow-left: Back to Implementation Overview](index.md){ .md-button .md-button--primary }
