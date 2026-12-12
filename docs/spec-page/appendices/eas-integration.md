## Appendix: EAS Integration Reference

This guide provides a comprehensive reference for integrating the Location Protocol with the Ethereum Attestation Service (EAS). While the Location Protocol is an implementation-agnostic specification, EAS serves as the reference implementation for creating, managing, and verifying location attestations on EVM-compatible blockchains.

This appendix covers the end-to-end workflow, from setting up the development environment to deploying and verifying attestations in production.

```mermaid
graph TD
    subgraph "(1) Setup"
        A[Define Schema String] --> B(Register Schema via SDK);
        B -- Generates --> C[Schema UID];
    end
    subgraph "(2) Attestation"
        D[Prepare Location Payload] --> E(Encode Payload with SchemaEncoder);
        C --> F{Build Attestation Object};
        E --> F;
        F --> G[Sign & Submit Attestation];
        G -- Returns --> H[Attestation UID];
    end
    subgraph "(3) Verification"
        H --> I[Query Attestation by UID];
        I --> J[Decode and Verify Payload];
    end
```

### EAS Setup and Configuration

To interact with the Ethereum Attestation Service, developers can use the EAS SDK. It provides the necessary tools to connect to the EAS smart contracts, register schemas, and manage attestations.

**1. Installation**

First, install the EAS SDK and `ethers` (a required peer dependency) into your JavaScript or TypeScript project using npm or yarn.

```bash
npm install @ethereum-attestation-service/eas-sdk ethers
```

**2. SDK Initialization**

To use the SDK, you must instantiate the `EAS` class with the contract address for your target network and connect it to an Ethereum provider and signer. The signer is necessary for any transaction that writes to the blockchain, such as registering a schema or creating an attestation.

```typescript
import { EAS } from "@ethereum-attestation-service/eas-sdk";
import { ethers } from "ethers";

// Network-specific EAS contract address
// This is the Sepolia testnet address
const EAS_CONTRACT_ADDRESS = "0xC2679fBD37d54388Ce493F1DB75320D236e1815e";

// Initialize the EAS SDK
const eas = new EAS(EAS_CONTRACT_ADDRESS);

// Connect to a provider and signer
// Replace with your actual provider and signer setup
const provider = new ethers.JsonRpcProvider("YOUR_JSON_RPC_URL");
const signer = new ethers.Wallet("YOUR_PRIVATE_KEY", provider);
eas.connect(signer);
```

### Schema Registration

An EAS schema defines the structure and data types for an attestation. For the Location Protocol, the reference schema below has one field for each of the four base fields, and can be extended with composable fields for more complex use cases. An alternative single-payload schema is noted below.

The reference schema is **field-level**: each base field, and each composable field an application uses, is its own schema field. Indexers and explorers can then read every value directly, without decoding the attestation first.

**1. Define the Schema String**

A schema is defined as a comma-separated string of `type name` pairs. The base schema for the Location Protocol is:

```typescript
const schemaString =
  "string lp_version, string srs, string location_type, string location";
```

- `lp_version` is the semantic version string (e.g., `"1.0.0"`), as required by the [data model](../specification/data-model.md).
- `location` is the payload's `location` value. When it is not already a string, it is serialized as canonical JSON: keys sorted at every level and no insignificant whitespace, as in step 2 of the [encoding procedures](../implementation/encoding.md#encoding-procedures). For example, `"[-103.771556,44.967243]"` for `coordinate-decimal+lon-lat`, or `'{"coordinates":[-103.771556,44.967243],"type":"Point"}'` for `geojson-point`. The same value then produces the same on-chain string in every client.

Composable fields are appended as additional fields with their [defined types](../specification/composable-fields.md). For example, a schema that records an event time, media, structured attributes, and a stamp:

```typescript
const extendedSchemaString =
  "string lp_version, string srs, string location_type, string location, " +
  "uint256 event_timestamp, string media_type, string media_data, " +
  "string attributes, string stamp_type, string stamp";
```

!!! note "Alternative: single-payload schema"
    An application that must preserve the canonical encoded bytes end to end, for example to verify a payload signature made outside EAS, can instead register `"string locationPayload"`. Its value is the complete payload encoded per the [encoding guide](../implementation/encoding.md). The trade-off is that indexers and explorers can no longer read individual fields without decoding the payload.

**2. Register the Schema**

Schemas must be registered with the `SchemaRegistry` contract on the desired network. This action costs gas and creates a unique identifier (`schemaUID`) for the schema string. Once registered, a schema can be used by anyone to create attestations.

The following example demonstrates how to register a schema using the EAS SDK:

```typescript
import { SchemaRegistry } from "@ethereum-attestation-service/eas-sdk";

// Sepolia testnet Schema Registry contract address
const SCHEMA_REGISTRY_ADDRESS = "0x0a7E2Ff54e76B8E6659aedc9103FB21c038050D0";

const schemaRegistry = new SchemaRegistry(SCHEMA_REGISTRY_ADDRESS);
schemaRegistry.connect(signer); // Use the same signer as before

const schemaString =
  "string lp_version, string srs, string location_type, string location";
const revocable = true; // Set to 'true' if attestations using this schema can be revoked

const transaction = await schemaRegistry.register({
  schema: schemaString,
  revocable,
});

// Wait for the transaction to be mined
const newSchemaUID = await transaction.wait();
console.log("New Schema UID:", newSchemaUID);
```

After registration, the `schemaUID` can be used to create attestations. You can view registered schemas on an explorer like EASSCAN. The `schemaUID` is derived from the schema string, the resolver address, and the revocable flag, so the same registration has the same UID on every network. If the schema is already registered on a network, reuse its UID; registering it again fails. Pin the `schemaUID` in your application (see [Deployment and Best Practices](#deployment-and-best-practices)).

!!! note "Legacy schema UID"
    Earlier versions of this appendix used `"string srs, string location_type, string location, uint8 lp_version"`, cited with the schema UID `0xedd6b005e276227690314960c55a3dc6e088611a709b4fbb4d40c32980640b9a`. A `uint8` cannot hold the required semantic version string, so new integrations should not use that schema.

### Attestation Creation

Creating an attestation involves preparing a data payload that matches a registered schema, encoding it, and submitting it to the EAS contract.

**1. Prepare and Encode the Location Payload**

The `SchemaEncoder` class is used to encode the structured payload data into a format that the EAS contract understands.

```typescript
import { SchemaEncoder } from "@ethereum-attestation-service/eas-sdk";

// 1. Define the data payload matching the schema
const locationPayload = [
  { name: "lp_version", value: "1.0.0", type: "string" },
  { name: "srs", value: "http://www.opengis.net/def/crs/OGC/1.3/CRS84", type: "string" },
  { name: "location_type", value: "coordinate-decimal+lon-lat", type: "string" },
  { name: "location", value: JSON.stringify([-103.771556, 44.967243]), type: "string" },
];

// 2. Initialize the SchemaEncoder with the schema string
const schemaEncoder = new SchemaEncoder(
  "string lp_version, string srs, string location_type, string location"
);

// 3. Encode the data
const encodedData = schemaEncoder.encodeData(locationPayload);
```

**2. Submit the Attestation**

With the encoded data and the `schemaUID`, you can create the attestation object and submit it using the `eas.attest` method. This creates an on-chain record and returns a unique `attestationUID` for the new attestation.

```typescript
// The schemaUID of the registered schema
const schemaUID = "YOUR_SCHEMA_UID";

const tx = await eas.attest({
  schema: schemaUID,
  data: {
    recipient: "0xFD50b031E778fAb33DfD2Fc3Ca66a1EeF0652165", // The recipient of the attestation
    expirationTime: 0, // 0 for no expiration
    revocable: true, // Must match the schema's revocable status
    data: encodedData,
  },
});

const newAttestationUID = await tx.wait();

console.log("New Attestation UID:", newAttestationUID);
```

### Attestation Verification

Attestations can be verified either on-chain using resolver contracts or off-chain using the EAS SDK. Off-chain verification is common for applications that do not require immediate on-chain logic.

**1. Querying an Attestation**

To verify an attestation, first retrieve it from the EAS contract using its `attestationUID`.

```typescript
const attestationUID = "YOUR_ATTESTATION_UID"; // The UID from the creation step

const attestation = await eas.getAttestation(attestationUID);

console.log(attestation);
```

The returned object contains all properties of the attestation, including the `attester`, `schemaUID`, `recipient`, and the encoded `data` payload.

**2. Verifying the Payload**

After fetching the attestation, you can decode the `data` field to verify its contents. This involves ensuring the attestation uses the correct schema, was created by a trusted attester, and that the payload data is valid.

```typescript
// Assuming 'attestation' is the object fetched in the previous step
// and 'schemaEncoder' is initialized with the correct schema string.

const decodedData = schemaEncoder.decodeData(attestation.data);

console.log("Decoded Data:", decodedData);
// Further validation logic can be applied to the decoded data.
```

### Off-chain Attestations

An off-chain attestation is a Location Protocol record that an attester signs but does not submit to the EAS contract. It is a portable object: whoever holds it can verify it without a blockchain connection or an EAS service, and it costs no gas to create. It is the signature layer referred to in [Verification Procedures](../implementation/encoding.md#verification-procedures).

#### Structure

An off-chain attestation has two layers:

1. **EIP-712 typed data, the signed part.** The `domain`, `primaryType`, `types` and `message` objects follow [EIP-712](https://eips.ethereum.org/EIPS/eip-712), which defines how they are hashed and signed. Any EIP-712 library can check the signature.
2. **The EAS envelope.** EAS wraps the typed data in a `sig` object, adds the `signature` and the attestation `uid`, and places the attester's address in a `signer` field next to `sig`.

| Field | Layer | Signed | Description |
| --- | --- | --- | --- |
| `signer` | EAS | no | The attester's address, as claimed by whoever wrote the file. See [Trust](#trust). |
| `sig.domain` | EIP-712 | yes | Binds the signature to one chain and EAS contract: `name` (`"EAS Attestation"`), `version` (the EAS contract version, a string such as `"0.26"`), `chainId` and `verifyingContract`. |
| `sig.primaryType` | EIP-712 | — | `"Attest"`. |
| `sig.types` | EIP-712 | — | The field list of `Attest`. It MAY also include `EIP712Domain`. EIP-712 defines the domain fields and their order, so verifiers derive the domain type from `domain` and MUST NOT require this entry. Writers SHOULD leave it out, as EAS does: the EAS SDK compares `types` exactly with its own field lists and rejects an envelope that includes `EIP712Domain`. |
| `sig.message` | EIP-712 | yes | The attestation itself (see the next table). |
| `sig.signature` | EAS | — | The attester's ECDSA signature over the EIP-712 digest, as an object with `v`, `r` and `s`. |
| `sig.uid` | EAS | no | The attestation identifier, a hash of the message. See [Computing the UID](#computing-the-uid) and [Trust](#trust). |

The `message` holds the fields of the `Attest` type:

| Field | Type | Description |
| --- | --- | --- |
| `version` | `uint16` | The envelope version: `1`, or `2` for envelopes with a `salt`. Legacy envelopes have no `version` field. New attestations SHOULD use version `2`. |
| `schema` | `bytes32` | The UID of the registered EAS schema that `data` follows. |
| `recipient` | `address` | The subject of the attestation, or the zero address for none. See [Self-attestations](#self-attestations). |
| `time` | `uint64` | When the attestation was signed, in Unix seconds, as reported by the attester. |
| `expirationTime` | `uint64` | When the attestation expires, in Unix seconds; `0` for never. |
| `revocable` | `bool` | Whether the attester can revoke the attestation. |
| `refUID` | `bytes32` | The UID of a related attestation, or zero bytes for none. |
| `data` | `bytes` | The Location Protocol payload, ABI-encoded according to `schema` (see [Attestation Creation](#attestation-creation)). |
| `salt` | `bytes32` | Version 2 only. 32 random bytes, so that two attestations with the same content have different UIDs. |

Fields in `message` that are not listed in `types`, such as the `nonce` field some EAS tools add, are not signed and MUST be ignored during verification.

#### Integer Fields in JSON

EIP-712 defines how integers are signed, but not how they are written in JSON. EAS tools use both JSON numbers and strings, so this specification sets the following rules:

| Field | Write as | Accept when reading |
| --- | --- | --- |
| `domain.chainId` | string, e.g. `"11155111"` | number or string |
| `message.time` | string, e.g. `"1694227180"` | number or string |
| `message.expirationTime` | string, e.g. `"0"` | number or string |
| `message.version` | number, e.g. `2` | number |

- **Writing:** implementations SHOULD write `chainId`, `time` and `expirationTime` as strings of decimal digits, and MUST NOT write any of them as a JSON number greater than 2<sup>53</sup>

> The standard as defined in [RFC 8259 §6](https://www.rfc-editor.org/rfc/rfc8259#section-6)

- Implementations MUST write `message.version` as a JSON number: it selects the envelope format, and EAS rejects an attestation whose `version` is a string.
- **Reading:** verifiers MUST accept `chainId`, `time` and `expirationTime` either as a JSON number or as a string of decimal digits, and MUST convert them to integers before any comparison, hashing or signature check.

The two forms give the same signature and the same UID, because both are computed from the integer value, not from the JSON text.

#### Computing the UID

The `uid` is the Keccak-256 hash of the following values, packed in this order with Solidity's `abi.encodePacked` rules (`solidityPackedKeccak256` in ethers). This is the EAS SDK's [`getOffchainUID`](https://github.com/ethereum-attestation-service/eas-sdk/blob/master/src/offchain/offchain.ts).

| # | Value | Packed as |
| --- | --- | --- |
| 1 | `message.version` | `uint16`, 2 bytes |
| 2 | `message.schema` | the UTF-8 bytes of the `schema` string exactly as written, `0x` included (66 bytes), not its 32-byte value |
| 3 | `message.recipient` | `address`, 20 bytes |
| 4 | the zero address | `address`, 20 bytes, in the place of the attester |
| 5 | `message.time` | `uint64`, 8 bytes |
| 6 | `message.expirationTime` | `uint64`, 8 bytes |
| 7 | `message.revocable` | `bool`, 1 byte |
| 8 | `message.refUID` | `bytes32`, 32 bytes |
| 9 | `message.data` | `bytes`, as is |
| 10 | `message.salt` | `bytes32`, 32 bytes |
| 11 | `0` | `uint32`, 4 bytes |

Version 1 envelopes leave out `salt` (row 10). Legacy envelopes also leave out `version` (row 1).

#### Creating an Off-chain Attestation

1. Encode the Location Payload into `data` with the registered schema, as in [Attestation Creation](#attestation-creation).
2. Build the `message` with every field in the `message` table under [Structure](#structure). Set `version` to `2`, `time` to the current time, and `salt` to 32 new random bytes.
3. Sign the EIP-712 typed data with the attester's key, for example with `eth_signTypedData_v4` or the EAS SDK's `signOffchainAttestation` (see the [EAS SDK example](../implementation/examples.md#eas-sdk-javascripttypescript)).
4. Compute the `uid` as described in [Computing the UID](#computing-the-uid), and write the envelope as JSON, following [Integer Fields in JSON](#integer-fields-in-json).

#### Verifying an Off-chain Attestation

A verifier MUST make the following checks. The first four are what the EAS SDK's `verifyOffchainAttestationSignature` does.

1. **Envelope.** `message.version` is a supported envelope version, `primaryType` is `"Attest"`, and `types.Attest` is the field list for that version.
2. **Domain.** `domain.name` is `"EAS Attestation"`, and `domain.chainId` and `domain.verifyingContract` are the chain and EAS contract the verifier expects.
3. **UID.** The `uid` equals the UID recomputed from `message`, as described in [Computing the UID](#computing-the-uid).
4. **Signature.** The address recovered from the signature over the EIP-712 digest equals the attester's address, obtained as described in [Trust](#trust).
5. **Payload.** `data` decodes with the schema named by `schema`, and the decoded payload is a valid Location Payload.

Depending on the application, a verifier SHOULD also check `expirationTime` against the current time and, if it has access to the chain, whether the attester has revoked the attestation (the EAS contract's off-chain revocation record for the attester and `uid`).

#### Trust

A valid signature proves which address signed the attestation. It does not prove that the address belongs to anyone in particular, or that the claim is true.

- **The attester's address MUST come from outside the file**: a wallet address the verifier already knows, an allowlist of trusted attesters, or a registry. The `signer` field is a claim. A tampered file can carry a `signer` and a recomputed `uid` that match its new signature, so a match with the file's own `signer` field is not authentication.
- **The UID identifies content, not authorship.** It is computed from `message` alone. It does not include the attester's address or the `domain`, so the same message signed by another key, or for another chain, has the same UID.
- **`message.time` is reported by the attester.** For an independent record of when the attestation existed, the attester can timestamp its `uid` on-chain with the EAS contract.

##### Self-attestations

When attesters attest about themselves, for example a person recording where they captured a photo, they SHOULD set `recipient` to their own address. Because `recipient` is part of the UID, the UID then commits to the attester: a verifier holding a trusted UID MAY accept the attestation if the signature recovers to `recipient`, without knowing the attester's address in advance. Anyone who re-signs the message with another key either keeps the original `recipient`, which no longer matches the recovered address, or changes it, which changes the UID.

#### Example

This off-chain attestation was [downloaded](https://docs.attest.org/docs/tutorials/storing-offchain-data#download-the-raw-data) from the EAS explorer. It uses a version 1 envelope and a non-Location Protocol schema, and it shows the integer forms above and an unsigned `nonce` field:

```json
{
  "signer": "0xeee68aECeB4A9e9f328a46c39F50d83fA0239cDF",
  "sig": {
    "domain": {
      "name": "EAS Attestation",
      "version": "0.26",
      "chainId": "1",
      "verifyingContract": "0xA1207F3BBa224E2c9c3c6D5aF63D0eb1582Ce587"
    },
    "primaryType": "Attest",
    "types": {
      "Attest": [
        { "name": "version", "type": "uint16" },
        { "name": "schema", "type": "bytes32" },
        { "name": "recipient", "type": "address" },
        { "name": "time", "type": "uint64" },
        { "name": "expirationTime", "type": "uint64" },
        { "name": "revocable", "type": "bool" },
        { "name": "refUID", "type": "bytes32" },
        { "name": "data", "type": "bytes" }
      ]
    },
    "message": {
      "version": 1,
      "schema": "0xf58b8b212ef75ee8cd7e8d803c37c03e0519890502d5e99ee2412aae1456cafe",
      "recipient": "0x0000000000000000000000000000000000000000",
      "time": "1694227180",
      "expirationTime": "0",
      "refUID": "0x0000000000000000000000000000000000000000000000000000000000000000",
      "revocable": true,
      "data": "0x000000000000000000000000000000000000000000000000000000000000002000000000000000000000000000000000000000000000000000000000000000495468697320697320616e206f6666636861696e206174746573746174696f6e2120436f6d706c6574656c7920707269766174652e2050617373656420706565722d746f2d706565722e0000000000000000000000000000000000000000000000",
      "nonce": "0"
    },
    "signature": {
      "v": 27,
      "r": "0x948e36add4753524c1ff0224427bc964e1262c5239d73d749d44aaead6ae6320",
      "s": "0x59f7d812eb10323204f115aa18315b238dac4da609b0b5aec4d5892a23d55029"
    },
    "uid": "0x9daf896fdad6ecb405f86d94395fecd4902461a2276180c6fa1d5c979bbf97d5"
  }
}
```

### Deployment and Best Practices

When moving to production, consider the following factors to ensure security, efficiency, and reliability.

**Network Selection**
EAS is deployed on multiple networks. For development and testing, use a testnet like Sepolia. For production, choose a mainnet such as Ethereum, Base, Optimism, or Arbitrum based on your application's cost and performance requirements.

**Gas Considerations**
On-chain transactions, including schema registration and attestation, require gas fees. Gas costs are influenced by network congestion and the size of the transaction data. For attestations with large payloads, the cost can be significant.

**Handling Large Payloads with IPFS**
To manage costs for large data payloads, such as high-resolution images or videos associated with a location, it is recommended to store the data on a decentralized storage network like IPFS. The Location Protocol's `media_data` field can store the IPFS Content Identifier (CID) of the file, and `stamp` can store the CID of a proof bundle, keeping the on-chain payload small and cost-effective.

**Security Best Practices**

- **Key Management**: The private key used for signing attestations is a critical asset. Use secure key management solutions like hardware wallets or services like Safe to protect the attester's identity.
- **Schema Version Pinning**: Always use a specific, trusted `schemaUID` in your application. Do not dynamically generate it from a schema string, as this could expose your application to a malicious schema registered with the same string but different properties (e.g., a different resolver).
- **Input Validation**: Sanitize all data used to create payloads to prevent injection attacks or malformed attestations.

**Troubleshooting Common Errors**

- **Invalid SchemaUID**: Ensure the `schemaUID` exists on the target network and corresponds to the schema string you are using for encoding.
- **Transaction Reverted**: This can happen due to insufficient gas, an incorrect signer, or mismatched data (e.g., trying to create a non-revocable attestation with a revocable schema). Check the transaction details on a block explorer for more information.
- **Encoding/Decoding Mismatch**: Verify that the data types and field names in your payload object exactly match the schema string used by the `SchemaEncoder`. Any discrepancy will lead to errors.

---

[:material-arrow-left: Back to Appendices Overview](index.md){ .md-button .md-button--primary }
