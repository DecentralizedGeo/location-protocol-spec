This guide provides a step-by-step workflow for integrating the Location Protocol into applications. It covers the entire lifecycle, from preparing location data to creating and verifying on-chain attestations, using the Ethereum Attestation Service (EAS) as a reference implementation.

## Implementation Workflow

The end-to-end process involves preparing a standards-compliant data payload, encoding and signing it, submitting it as an attestation, and finally, verifying its integrity.

### Workflow Diagram

The following diagram illustrates the complete attestation lifecycle, including local (synchronous) and on-chain (asynchronous) verification paths.

```mermaid
graph TD
    A[Data Preparation: Create Location Payload] --> B{Schema Validation};
    B -- Success --> C[Payload Encoding];
    B -- Failure --> D[Error: Fix Payload Structure];
    C --> E[Signing and Submission];
    E -- EAS attestation --> F[EIP-712 signature off-chain, or transaction on-chain];
    E -- Payload signature --> G[Signature over the payload hash];
    F --> H{Verification};
    G --> H;
    H -- Off-chain --> I[Local: check the signature and the record];
    H -- On-chain --> J[Query the attestation service];
```

### Workflow Steps

Follow these procedures to create and verify a location attestation. Signing is optional: an unsigned Location Record stops after step 3.

**1. Data Preparation**
First, construct a Location Payload object containing the data you wish to attest to. This payload must include the required base fields (`lp_version`, `srs`, `location_type`, `location`) and any optional composable fields (`event_timestamp`, `media_data`, etc.) relevant to your use case.

- **Action**: Create a JSON object that conforms to the Location Protocol's data model.
- **Reference**: See the [Base Data Model](../specification/data-model.md) and [Composable Fields](../specification/composable-fields.md) documentation for field definitions.

**2. Schema Validation**
Before proceeding, validate your payload against the official Location Protocol JSON Schema. This step ensures structural and data type correctness, preventing downstream errors.

- **Action**: Use a standard JSON Schema validator (e.g., AJV) to check the payload against the published schema.
- **Error Handling**: If validation fails, review the error messages to correct missing fields, data type mismatches, or incorrect enum values.

**3. Payload Encoding**
Encode the payload for the way it will be carried. See [What a Signature Covers](encoding.md#what-a-signature-covers) for which encoding each kind of signature uses.

- **Payload as bytes**: Serialize the validated payload into deterministic CBOR ([RFC 8949](https://www.rfc-editor.org/rfc/rfc8949#section-4.2)), then into unpadded Base64url for transport, as in the [encoding procedures](encoding.md#encoding-procedures).
- **EAS field-level schema**: Map each payload field to its schema field. Serialize a `location` that is not a string with RFC 8785 canonical JSON. The EAS SDK's `SchemaEncoder` then ABI-encodes the values into the attestation's `data`; it does not produce CBOR. See [Attestation Creation](../appendices/eas-integration.md#attestation-creation).

**4. Signing and Submission**
How the record is signed depends on how it is carried.

- **EAS, off-chain**: Sign the attestation as EIP-712 typed data, for example with the EAS SDK's `signOffchainAttestation`. The signature covers the attestation message, which includes the ABI-encoded `data`; there is no separate payload hash to sign. See [Creating an Off-chain Attestation](../appendices/eas-integration.md#creating-an-off-chain-attestation).
- **EAS, on-chain**: Call `attest` on the EAS contract. The contract records the transaction's sender as the attester, so the request carries no separate signature. The transaction is final only once it is mined, which can take time depending on network conditions. Ensure your application is configured for the correct network (e.g., Sepolia for testing, Ethereum Mainnet for production) and has funds to cover gas fees.
- **Payload signature**: Compute the SHA-256 payload hash of the CBOR bytes and sign it with the signature scheme your application uses. Carry the signature with the payload. See [Verifying a Payload Signature](encoding.md#verifying-a-payload-signature).
- **Off-Chain Storage**: For large data such as media, store it on a decentralized storage network like IPFS and include the resulting Content Identifier (CID) in the payload. This minimizes on-chain data costs.

**5. Verification**
Verification confirms the authenticity and integrity of a signed Location Record. It can be done locally for immediate checks, or by querying the blockchain.

- **Local verification of an off-chain EAS attestation**: Make the checks in [Verifying an Off-chain Attestation](../appendices/eas-integration.md#verifying-an-off-chain-attestation): envelope, domain, UID, signature against an attester address the verifier trusts, and that `data` decodes to a valid Location Payload. This needs no network call.
- **Local verification of a payload signature**: Recompute the payload hash from the CBOR bytes and check the signature against it, as in [Verifying a Payload Signature](encoding.md#verifying-a-payload-signature).
- **On-chain verification**:

    1. Query the attestation service (e.g., EAS contract) using the attestation's unique ID (UID).
    2. Confirm that the attestation exists on-chain, is not revoked, and was made by the expected attester address.

### Troubleshooting Guide

Refer to this guide for common failure modes and their resolutions.

| Failure Mode                       | Common Cause(s)                                                                                                                 | Resolution Steps                                                                                                                                                                                                                                                                     |
| :--------------------------------- | :------------------------------------------------------------------------------------------------------------------------------ | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Schema Validation Failure**      | Missing required fields, incorrect data types, or invalid enum values.                                                          | 1. Compare the payload structure against the official [JSON Schema](../specification/schemas.md). <br> 2. Ensure all required fields (`lp_version`, `srs`, `location_type`, `location`) are present. <br> 3. Verify that data types (e.g., string, number) match the schema definition. |
| **Encoding Mismatch**              | Non-deterministic JSON serialization (e.g., inconsistent key order) before encoding. Using an incorrect encoding library.       | 1. Use a canonical CBOR or JSON library that guarantees deterministic output. <br> 2. Ensure field ordering is consistent during payload creation.                                                                                                                                   |
| **Signature Verification Failure** | The data signed does not exactly match the data being verified. The wrong private key was used.                                 | 1. Check which bytes the signature covers ([What a Signature Covers](encoding.md#what-a-signature-covers)): the payload hash for a payload signature, the EIP-712 message for an EAS attestation. <br> 2. Ensure the exact same encoding is used for both signing and verification. <br> 3. Verify the signer's address corresponds to the private key used to create the signature. |
| **EAS Transaction Reverted**       | Insufficient gas, incorrect schema UID, invalid recipient address, or attesting to a non-existent schema on the target network. | 1. Increase the gas limit for the transaction. <br> 2. Verify the Schema UID is correct for the network you are using (e.g., Sepolia vs. Mainnet). <br> 3. Ensure the schema is registered in the EAS Schema Registry on the correct network before attesting.                      |
| **Off-Chain Data Not Found**       | The CID in the attestation points to data that is no longer available or was never pinned on IPFS.                              | 1. Ensure that off-chain data is successfully uploaded and pinned to a reliable IPFS pinning service. <br> 2. Verify the CID is correct and accessible via a public IPFS gateway.                                                                                                    |

### Implementation Checklist

Use this checklist to ensure your integration is complete and ready for production.

- [ ] **Data Preparation**: Payloads are correctly structured with all required base fields.
- [ ] **Schema Validation**: A validation step is included to check all payloads against the official JSON Schema before processing.
- [ ] **Canonical Encoding**: Payloads are encoded deterministically: canonical CBOR for payload bytes, RFC 8785 canonical JSON for a `location` written as a string.
- [ ] **Signing**: Records are signed with the correct private key, over the bytes the chosen method defines: the EIP-712 attestation message for EAS, or the payload hash for a payload signature.
- [ ] **Attestation Service**: The integration correctly targets the desired attestation service (EAS or other) on the appropriate network.
- [ ] **Error Handling**: The application gracefully handles potential errors like schema violations, signature failures, and network transaction reversions.
- [ ] **Verification Logic**: Both local (synchronous) and on-chain (asynchronous) verification mechanisms are implemented as needed.
- [ ] **Off-Chain Storage**: If used, the IPFS integration includes robust pinning and CID management.
- [ ] **Network Configuration**: The application can be easily configured for different networks (e.g., testnets, mainnet).
- [ ] **Security**: Private keys are managed securely, and all inputs are sanitized.

---

[:material-arrow-left: Back to Implementation Overview](index.md){ .md-button .md-button--primary }
