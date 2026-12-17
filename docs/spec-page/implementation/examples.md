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
  lp_version: "0.3.1",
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
    "lp_version": "0.3.1",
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

## Attestation Submission

A validated payload can be submitted as an attestation. The Ethereum Attestation Service (EAS) is the reference implementation for this process.

### EAS SDK (JavaScript/TypeScript)

The EAS SDK simplifies interaction with the EAS smart contracts. This example demonstrates creating an off-chain attestation, which is signed but not submitted on-chain. See [Off-chain Attestations](../appendices/eas-integration.md#off-chain-attestations) for its structure and how to verify it.

It uses the field-level [reference schema](../appendices/eas-integration.md#schema-registration). `SchemaEncoder` matches values to schema fields by position, so they are passed in the order of the schema string, and a `location` that is not a string is written as JSON. The example uses RFC 8785 canonical JSON, the recommended form.

```typescript
import {
  EAS,
  SchemaEncoder,
  ZERO_BYTES32,
} from "@ethereum-attestation-service/eas-sdk";
import canonicalize from "canonicalize"; // RFC 8785 (JCS)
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

// 3. The registered reference schema. Values must follow this order.
const schemaEncoder = new SchemaEncoder(
  "string lp_version, string srs, string location_type, string location"
);
const schemaUID = "0x..."; // UID of your registered schema

// --- Create Attestation ---
async function createLocationAttestation(payload: LocationPayload) {
  const offchain = await eas.getOffchain();

  const location =
    typeof payload.location === "string"
      ? payload.location
      : canonicalize(payload.location)!;

  const attestationData = {
    recipient: ethers.ZeroAddress, // Or a specific recipient
    time: BigInt(Math.floor(Date.now() / 1000)), // Creation time, in seconds
    expirationTime: 0n, // No expiration
    revocable: true, // Only if the schema is revocable
    refUID: ZERO_BYTES32, // No related attestation
    schema: schemaUID,
    data: schemaEncoder.encodeData([
      { name: "lp_version", value: payload.lp_version, type: "string" },
      { name: "srs", value: payload.srs, type: "string" },
      { name: "location_type", value: payload.location_type, type: "string" },
      { name: "location", value: location, type: "string" },
    ]),
  };

  try {
    const signedOffchainAttestation = await offchain.signOffchainAttestation(
      attestationData,
      signer
    );
    console.log("Signed Off-chain Attestation:", signedOffchainAttestation);

    // This signed attestation can now be shared or stored.
    // For an independent record of when it existed, timestamp its UID on-chain with the EAS contract.

    return signedOffchainAttestation;
  } catch (error) {
    console.error("Error creating attestation:", error);
  }
}

// Payload from the first example (LocationPayload is defined there)
createLocationAttestation({
  lp_version: "0.3.1",
  srs: "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  location_type: "coordinate-decimal+lon-lat",
  location: [-74.006, 40.7128],
});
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
     * @notice Creates an on-chain attestation with a Location Protocol payload,
     * using the reference schema
     * "string lp_version, string srs, string location_type, string location".
     * The attester recorded by EAS is this contract, not msg.sender.
     * @param recipient The address receiving the attestation.
     * @param lpVersion The payload's lp_version.
     * @param srs The payload's srs.
     * @param locationType The payload's location_type.
     * @param location The payload's location: JSON, preferably RFC 8785, when
     * the value is not a string.
     * @return uid The UID of the newly created attestation.
     */
    function attestLocation(
        address recipient,
        string calldata lpVersion,
        string calldata srs,
        string calldata locationType,
        string calldata location
    ) public returns (bytes32) {
        // ABI-encode the values in the order of the schema string. abi.encode
        // does not check names, so a wrong order gives a wrong encoding.
        bytes memory encodedData = abi.encode(lpVersion, srs, locationType, location);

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

This is the most common pattern. After receiving an attestation, you decode its `data` with the schema string, rebuild the payload as described in [Schema Registration](../appendices/eas-integration.md#schema-registration), and validate it against the official Location Protocol JSON Schema. This checks the payload, not who signed it: check the signature or the on-chain record as well, as in [Verifying an Off-chain Attestation](../appendices/eas-integration.md#verifying-an-off-chain-attestation).

#### JavaScript/TypeScript (using AJV)

```typescript
import Ajv from "ajv";
import { SchemaEncoder } from "@ethereum-attestation-service/eas-sdk";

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

// The schema string the attestation's schema UID was registered with
const schemaEncoder = new SchemaEncoder(
  "string lp_version, string srs, string location_type, string location"
);

// Registered location types whose value is an array or an object, and is
// therefore written to the schema as JSON (preferably RFC 8785)
const JSON_LOCATION_TYPES = new Set([
  "coordinate-decimal+lon-lat",
  "coordinate-decimal+lat-lon",
  "geojson",
  "geojson-point",
  "geojson-line",
  "geojson-polygon",
  "scaledCoordinates",
]);

function rebuildPayload(data: string): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  for (const item of schemaEncoder.decodeData(data)) {
    const value = item.value.value;
    // Keep every field: a zero value ("" or 0n) means the field has no value.
    // uint256 fields, such as event_timestamp, decode as bigint; keep values
    // above 2^53 - 1 as strings rather than rounding them.
    payload[item.name] =
      typeof value === "bigint"
        ? value <= BigInt(Number.MAX_SAFE_INTEGER)
          ? Number(value)
          : value.toString()
        : value;
  }
  // The parsed value is for validation only. Code that stores or passes the
  // record on keeps the decoded string (or `data` itself), never a value
  // re-serialized from the parsed one.
  if (
    typeof payload.location === "string" &&
    JSON_LOCATION_TYPES.has(payload.location_type as string)
  ) {
    payload.location = JSON.parse(payload.location);
  }
  return payload;
}

function verifyPayload(data: string): boolean {
  try {
    // 1. Decode the attestation's data and rebuild the payload
    const payload = rebuildPayload(data);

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

// The attestation's data: attestation.data on-chain, or sig.message.data in
// an off-chain attestation. Here it is encoded locally for the example.
const data = schemaEncoder.encodeData([
  { name: "lp_version", value: "0.3.1", type: "string" },
  { name: "srs", value: "http://www.opengis.net/def/crs/OGC/1.3/CRS84", type: "string" },
  { name: "location_type", value: "coordinate-decimal+lon-lat", type: "string" },
  { name: "location", value: "[-74.006,40.7128]", type: "string" },
]);
const isVerified = verifyPayload(data);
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
| **Encoding**     | Pass values to `SchemaEncoder` in the order of the schema string, and write a non-string `location`, and `extensions`, with an RFC 8785 library. | Avoid building the `location` or `extensions` string by hand. A general-purpose JSON library gives valid JSON, but not RFC 8785 form. |
| **Attestations** | Prefer off-chain attestations for cost-effectiveness, especially for high-frequency data.                                       | Don't create on-chain attestations for every location update unless required for on-chain logic. |
| **Security**     | Securely manage the private keys used for signing attestations using hardware wallets or secure enclaves.                       | Don't hardcode private keys or expose them in client-side applications.                          |
| **Verification** | Verify the attester's address against a list of trusted sources before accepting an attestation's claims.                       | Don't blindly trust any attestation found on-chain without verifying its origin and content.     |

---

[:material-arrow-left: Back to Implementation Overview](index.md){ .md-button .md-button--primary }
