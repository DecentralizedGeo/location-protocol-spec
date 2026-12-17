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

An EAS schema defines the structure and data types for an attestation. For the Location Protocol, the reference schema below has one field for each of the four base fields, and can be extended with composable fields for more complex use cases.

The reference schema is **field-level**: each base field, and each composable field an application uses, is its own schema field. Indexers and explorers can then read every value directly, without decoding the attestation first.

**1. Define the Schema String**

A schema is defined as a comma-separated string of `type name` pairs. The base schema for the Location Protocol is:

```typescript
const schemaString =
  "string lp_version, string srs, string location_type, string location";
```

- `lp_version` is the semantic version string (e.g., `"0.3.1"`), as required by the [data model](../specification/data-model.md).
- `location` is the payload's `location` value. When the location type's value is an array or an object, writers MUST serialize it as valid JSON. They SHOULD write it without insignificant whitespace, and SHOULD write it in the canonical form of the JSON Canonicalization Scheme (JCS, [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785)) so that the same value gives the same string across writers. JCS output is always compact. For example, `"[-103.771556,44.967243]"` for `coordinate-decimal+lon-lat`, or `'{"coordinates":[-103.771556,44.967243],"type":"Point"}'` for `geojson-point`. JCS removes all insignificant whitespace, sorts object members by the UTF-16 code units of their names at every level, writes numbers as ECMAScript does (`-74.006`, not `-74.0060`; `-74`, not `-74.0`; `1e-7`, not `1e-07`), and escapes only the characters that JSON requires. Sorting keys with a general-purpose JSON library is not enough for JCS: libraries differ in how they write numbers and in how they order non-ASCII keys. Use an RFC 8785 library, such as `canonicalize` for JavaScript. Verification does not depend on this form, because a signature or UID covers `data` as stored (see [What an Attestation Covers](#what-an-attestation-covers)), and readers do not depend on it either (see the reader rules below).

Composable fields are appended as additional fields with their [defined types](../specification/composable-fields.md). For example, a schema that records an event time, media, structured attributes, and a stamp:

```typescript
const extendedSchemaString =
  "string lp_version, string srs, string location_type, string location, " +
  "uint256 event_timestamp, string media_type, string media_data, " +
  "string attributes, string stamp_type, string stamp";
```

A schema field for a base or composable field MUST use the payload field's name and the type listed for it: `uint256` for `event_timestamp`, `string` for every other field. Any other schema field is the application's own, and readers keep it as decoded.

ABI encoding cannot leave a field out, so an attestation gives every field in its schema a value. When a payload omits an optional field that the schema includes, writers MUST encode the field's zero value: `0` for a `uint256`, `""` for a `string`, and `"{}"` for `extensions`, whose value is a JSON object. Writers SHOULD include in their schema only the optional fields they use. Where a field applies but has no value, they SHOULD write an explicit value that their application defines rather than an empty one.

Readers MUST keep every field they decode, including fields the Location Protocol does not define. A zero value (`""` or `0`) means the field has no value; for rules that apply when a field is provided, such as validating `attributes` against `attributes_schema`, a field with no value counts as not provided.

A payload value that is an array or an object is written to a `string` schema field as valid JSON, which writers SHOULD write compact and in RFC 8785 form, as described for `location` above, and readers parse it back. This covers `location` for the array and object location types, and `extensions` when a schema includes it. Readers MUST treat `""` in `extensions` as `{}`.

Writers MUST pass every other value as it appears in the payload: a string unchanged, and an integer as an ABI integer of the same value, converting a whole-number float such as `1732552800.0`. In particular, they MUST NOT trim or normalize a string, and they SHOULD NOT write strings with leading or trailing whitespace in the first place. Strings MUST be valid Unicode, because ABI encoding writes them as UTF-8. An attestation records only the fields its schema includes: a payload field the schema leaves out is not carried or signed.

To rebuild the payload from an attestation, readers decode `data` with the schema string, parse `extensions` as JSON, and parse `location` as JSON when the location type's value is an array or an object: the `coordinate-decimal` types, the `geojson` types and `scaledCoordinates`. For the other registered types, `location` is used as it is. A [custom location type](../specification/location-types.md)'s definition says which applies; a reader that doesn't know a custom location type keeps `location` as the decoded string. The rebuilt payload is a parsed copy: readers keep the decoded strings alongside it, as the next paragraph requires.

Readers, decoders and payload formats that carry an attestation's `location` or `extensions` MUST keep the decoded string unchanged, including when they also hold a parsed value, and MUST NOT write a re-serialized value in its place. A reader MAY hold a parsed value alongside the decoded string, for example to validate the payload or to index its geometry; anything that stores or passes on the record keeps the decoded string, or `data` itself. Verifiers check a signature or UID against `data` as stored and MUST NOT rebuild either field from a parsed value. Readers MUST NOT depend on member order, whitespace or number form in either field: they parse it and treat numbers by value, so `-74` and `-74.0` are the same number, and a whole-number value such as `-1224194.0` or `-1.224194E6` is accepted where an integer is expected (`scaledCoordinates` `x`, `y` and `scale`). So that every reader gets the same value, writers SHOULD write integers no larger than 2^53 − 1 in magnitude, the largest that an IEEE 754 double holds exactly, which is also the limit RFC 8785 works within.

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

After registration, the `schemaUID` can be used to create attestations. You can view registered schemas on an explorer like EASSCAN. The `schemaUID` is derived from the schema string, the resolver address, and the revocable flag, so the same registration has the same UID on every network. If the schema is already registered on a network, reuse its UID; registering it again fails.

!!! note "Field order is part of the schema"
    The schema UID is computed from the schema string, so the same fields in a different order give a different UID. When you attest with an existing schema:

    1. Use its schema string exactly, with the fields in the same order.
    2. Pass the data values in that same order.

### Attestation Creation

Creating an attestation involves preparing a data payload that matches a registered schema, encoding it, and submitting it to the EAS contract.

**1. Prepare and Encode the Location Payload**

The `SchemaEncoder` class is used to encode the structured payload data into a format that the EAS contract understands.

```typescript
import { SchemaEncoder } from "@ethereum-attestation-service/eas-sdk";
import canonicalize from "canonicalize"; // RFC 8785 (JCS)

// 1. Define the data payload matching the schema, in the schema string's order
const locationPayload = [
  { name: "lp_version", value: "0.3.1", type: "string" },
  { name: "srs", value: "http://www.opengis.net/def/crs/OGC/1.3/CRS84", type: "string" },
  { name: "location_type", value: "coordinate-decimal+lon-lat", type: "string" },
  { name: "location", value: canonicalize([-103.771556, 44.967243])!, type: "string" },
];

// 2. Initialize the SchemaEncoder with the schema string
const schemaEncoder = new SchemaEncoder(
  "string lp_version, string srs, string location_type, string location"
);

// 3. Encode the data
const encodedData = schemaEncoder.encodeData(locationPayload);
```

`SchemaEncoder.encodeData` matches values to schema fields by position. It requires one value for each field, checks each value's name and type against the field in the same position, and ABI-encodes the values in that order; `decodeData` also decodes by position. Writers MUST therefore pass the values in the order of the registered schema string, which need not be the order of the payload's keys. Any other ABI encoder, such as Solidity's `abi.encode`, MUST encode the values in that order too. Such an encoder may not check names, so values out of order produce a wrong encoding rather than an error.

**2. Submit the Attestation**

With the encoded data and the `schemaUID`, you can create the attestation object and submit it using the `eas.attest` method. This creates an on-chain record and returns a unique `attestationUID` for the new attestation.

```typescript
// The schemaUID of the registered schema
const schemaUID = "YOUR_SCHEMA_UID";

const tx = await eas.attest({
  schema: schemaUID,
  data: {
    recipient: "0xFD50b031E778fAb33DfD2Fc3Ca66a1EeF0652165", // The recipient of the attestation
    expirationTime: 0n, // 0n for no expiration
    revocable: true, // true only if the schema is revocable
    data: encodedData,
  },
});

const newAttestationUID = await tx.wait();

console.log("New Attestation UID:", newAttestationUID);
```

### What an Attestation Covers

An EAS attestation covers the payload's fields as the schema ABI-encodes them in `data`. The Location Protocol defines no other hash or signature over the payload.

- **Off-chain**: the attester's EIP-712 signature covers the attestation message, which includes `data` (see [Off-chain Attestations](#off-chain-attestations)).
- **On-chain**: the EAS contract stores `data` with the attestation and records an attester, which may be an account or a contract. For `attest` and `multiAttest`, the attester is the caller. For `attestByDelegation` and `multiAttestByDelegation`, it is the account whose signature the contract checked; the signature itself is not stored. For an attestation made through `EIP712Proxy`, the contract records the proxy, and the proxy's `getAttester(uid)` returns the signer. A verifier reads the attestation from the contract instead of checking a signature.

Either form shows which account made the record. It does not show who controls that account, or that the location claim is true (see [Trust](#trust)).

### Attestation Verification

An on-chain attestation is verified by reading it from the EAS contract with `getAttestation`. Resolver contracts run when an attestation is made or revoked, not when it is verified. An off-chain attestation is verified as described in [Verifying an Off-chain Attestation](#verifying-an-off-chain-attestation).

**1. Querying an Attestation**

To verify an attestation, first retrieve it from the EAS contract using its `attestationUID`.

```typescript
const attestationUID = "YOUR_ATTESTATION_UID"; // The UID from the creation step

const attestation = await eas.getAttestation(attestationUID);

console.log(attestation);
```

The returned object contains all properties of the attestation, including the `attester`, `schema`, `recipient`, and the encoded `data` payload.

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

An off-chain attestation is a Location Protocol record that an attester signs but does not submit to the EAS contract. Whoever holds it can verify it without a blockchain connection or an EAS service. Its signature is an EIP-712 signature over the attestation message (see [What an Attestation Covers](#what-an-attestation-covers)).

#### Structure

An off-chain attestation is [EIP-712](https://eips.ethereum.org/EIPS/eip-712) typed data inside an EAS envelope. EIP-712 defines how `domain`, `primaryType`, `types` and `message` are hashed and signed, so any EIP-712 library can check the signature. EAS adds the rest: the `sig` wrapper, the `signature`, the `uid` and the `signer`.

```text
{
  "signer": "0x…",                  // the attester's address: a claim, not signed (see Trust)
  "sig": {
    "domain": {                     // signed: binds the signature to one chain and EAS contract
      "name": "EAS Attestation",
      "version": "0.26",            // the EAS contract version, a string
      "chainId": "1",
      "verifyingContract": "0x…"
    },
    "primaryType": "Attest",
    "types": { "Attest": [ … ] },   // the field list of Attest
    "message": { … },               // signed: the attestation itself
    "signature": { "v": 27, "r": "0x…", "s": "0x…" },  // ECDSA, over the EIP-712 digest
    "uid": "0x…"                    // a hash of the message, not signed
  }
}
```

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

Only the fields listed in `types` are signed. Verifiers MUST ignore any other field in `message`, such as the `nonce` that some EAS tools add.

`types` MAY also include `EIP712Domain`, but writers SHOULD leave it out, as EAS does: the EAS SDK compares `types` exactly with its own field lists and rejects an envelope that includes it. Verifiers MUST NOT require it, because EIP-712 already fixes the order and types of the domain fields it uses.

#### Integer Fields in JSON

EIP-712 defines how integers are signed, not how they are written in JSON, and EAS tools write both numbers and strings. This specification therefore sets the following rules:

- Writers SHOULD write `domain.chainId`, `message.time` and `message.expirationTime` as strings of decimal digits, such as `"11155111"`. They MUST NOT write any of them as a JSON number greater than 2<sup>53</sup> − 1, the largest integer that is interoperable under [RFC 8259 §6](https://www.rfc-editor.org/rfc/rfc8259#section-6).
- Writers MUST write `message.version` as a JSON number, such as `2`. It selects the envelope format.
- Verifiers MUST accept `chainId`, `time` and `expirationTime` as either a JSON number or a string of decimal digits, and MUST convert them to integers before any comparison, hashing or signature check.

Both forms give the same signature and the same UID, because these are computed from the integer value, not from the JSON text.

#### Computing the UID

The `uid` is the Keccak-256 hash of the message fields, packed in this order with Solidity's `abi.encodePacked` rules:

```solidity
uid = keccak256(abi.encodePacked(
    uint16(version),         // omitted in legacy envelopes
    bytes(schema),           // the 66-character "0x…" string as UTF-8, not its 32-byte value
    address(recipient),
    address(0),              // in the place of the attester
    uint64(time),
    uint64(expirationTime),
    bool(revocable),
    bytes32(refUID),
    bytes(data),
    bytes32(salt),           // version 2 only
    uint32(0)
));
```

Version 1 envelopes leave out `salt`, and legacy envelopes also leave out `version`.

`schema` is hashed as the string is written, so `0xAB…` and `0xab…` give different UIDs. Writers SHOULD write `schema`, `uid` and addresses in lower-case hex. Verifiers MUST hash `schema` exactly as written, and SHOULD compare `uid` case-insensitively. The EAS SDK implements this as [`getOffchainUID`](https://github.com/ethereum-attestation-service/eas-sdk/blob/master/src/offchain/offchain.ts), using `solidityPackedKeccak256` from ethers.

#### Creating an Off-chain Attestation

1. Encode the Location Payload into `data` with the registered schema, as in [Attestation Creation](#attestation-creation).
2. Build the `message` with every field in the table under [Structure](#structure). Set `version` to `2`, `time` to the current time, and `salt` to 32 new random bytes.
3. Sign the EIP-712 typed data with the attester's key, for example with `eth_signTypedData_v4` or the EAS SDK's `signOffchainAttestation` (see the [EAS SDK example](../implementation/examples.md#eas-sdk-javascripttypescript)).
4. [Compute the `uid`](#computing-the-uid) and write the envelope as JSON, following the [integer rules](#integer-fields-in-json).

#### Verifying an Off-chain Attestation

A verifier MUST make the following checks. The EAS SDK's `verifyOffchainAttestationSignature` makes the first four, for the envelope version its `Offchain` instance was built with: version 2 for the instance from `eas.getOffchain()`, so a version 1 envelope needs `new Offchain(config, OffchainAttestationVersion.Version1, eas)`. It throws on a domain mismatch rather than returning `false`, and compares `verifyingContract` exactly, including its case.

1. **Envelope.** `message.version` is a supported envelope version, `primaryType` is `"Attest"` (`"Attestation"` in legacy envelopes), and `types.Attest` is the field list for that version.
2. **Domain.** `domain.name` is `"EAS Attestation"`, and `domain.chainId` and `domain.verifyingContract` are the chain and EAS contract the verifier expects. Verifiers MUST compare addresses case-insensitively.
3. **UID.** The `uid` equals the [UID recomputed](#computing-the-uid) from `message`.
4. **Signature.** The address recovered from the signature over the EIP-712 digest is the attester's address, which the verifier obtains as [Trust](#trust) requires.
5. **Payload.** `data` decodes with a schema string whose UID, computed from that string, the resolver and the revocable flag, equals the attestation's `schema`. The payload [rebuilt](#schema-registration) from it validates against the Location Protocol schema.

Depending on the application, a verifier SHOULD also check `expirationTime` against the current time. If it has access to the chain, it SHOULD check whether the attester has revoked the attestation, using the EAS contract's off-chain revocation record for the attester and `uid`.

#### Trust

A valid signature proves which address signed the attestation. It does not prove that the address belongs to anyone in particular, or that the claim is true.

The attester's address MUST come from outside the file: a wallet address the verifier already knows, an allowlist of trusted attesters, or a registry. The `signer` field is only a claim. A tampered file can carry a `signer` and a recomputed `uid` that match its new signature, so a match with the file's own `signer` is not authentication.

The UID identifies content, not authorship. It is computed from `message` alone and includes neither the attester's address nor the `domain`, so the same message signed by another key, or for another chain, has the same UID.

The attester also reports `message.time`. For an independent record of when the attestation existed, the attester can timestamp its `uid` on-chain with the EAS contract.

##### Self-attestations

Attesters who attest about themselves, such as a person recording where they captured a photo, SHOULD set `recipient` to their own address. Because `recipient` is part of the UID, the UID then commits to the attester: a verifier holding a trusted UID MAY accept the attestation if the signature recovers to `recipient`, without knowing the attester's address in advance. Anyone who re-signs the message with another key must either keep the original `recipient`, which no longer matches the recovered address, or change it, which changes the UID.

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
On-chain transactions, including schema registration and attestation, require gas fees. Gas costs are influenced by network congestion and the size of the transaction data. The Location Protocol sets no maximum payload size, but for attestations with large payloads the cost can be significant.

**Handling Large Payloads with IPFS**
To manage costs for large data payloads, such as high-resolution images or videos associated with a location, it is recommended to store the data on a decentralized storage network like IPFS. The Location Protocol's `media_data` field can store the IPFS Content Identifier (CID) of the file, and `stamp` can store the CID of a proof bundle, keeping the on-chain payload small and cost-effective.

**Security Best Practices**

- **Key Management**: The private key used for signing attestations is a critical asset. Use secure key management solutions like hardware wallets or services like Safe to protect the attester's identity.
- **Input Validation**: Sanitize all data used to create payloads to prevent injection attacks or malformed attestations.

**Troubleshooting Common Errors**

- **Invalid SchemaUID**: Ensure the `schemaUID` exists on the target network and corresponds to the schema string you are using for encoding.
- **Transaction Reverted**: This can happen due to insufficient gas, an incorrect signer, or mismatched data (e.g., a revocable attestation under a non-revocable schema). Check the transaction details on a block explorer for more information.
- **Encoding/Decoding Mismatch**: Verify that the field names, data types and order of the values you pass to the `SchemaEncoder` exactly match the schema string. `SchemaEncoder` matches values by position, so values out of order cause errors or a wrong encoding.

---

[:material-arrow-left: Back to Appendices Overview](index.md){ .md-button .md-button--primary }
