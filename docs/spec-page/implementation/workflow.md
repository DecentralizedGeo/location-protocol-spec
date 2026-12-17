This guide provides a step-by-step workflow for integrating the Location Protocol into applications. It covers the entire lifecycle, from preparing location data to creating and verifying attestations, on-chain or off-chain, using the Ethereum Attestation Service (EAS) as a reference implementation.

## Implementation Workflow

The end-to-end process involves preparing a standards-compliant data payload, mapping it to an EAS schema, signing it as an attestation, on-chain or off-chain, and finally, verifying it.

### Workflow Diagram

The following diagram illustrates the complete attestation lifecycle, including local (synchronous) and on-chain (asynchronous) verification paths.

```mermaid
graph TD
    A[Data Preparation: Create Location Payload] --> B{Schema Validation};
    B -- Success --> S{Sign the record?};
    S -- No --> U[Unsigned Location Record: the validated payload];
    S -- Yes --> C[Map Fields to the EAS Schema];
    B -- Failure --> D[Error: Fix Payload Structure];
    C --> E{Signing and Submission};
    E -- Off-chain --> F[EIP-712 signature];
    E -- On-chain --> G[attest transaction];
    F --> I[Verify locally: check the signature and the record];
    G --> J[Verify on-chain: query the attestation service];
```

### Workflow Steps

Follow these procedures to create and verify a location attestation. Signing is optional: an unsigned Location Record is the validated payload itself, and stops after step 2.

**1. Data Preparation**
First, construct a Location Payload object containing the data you wish to attest to. This payload must include the required base fields (`lp_version`, `srs`, `location_type`, `location`) and any optional composable fields (`event_timestamp`, `media_data`, etc.) relevant to your use case.

- **Action**: Create a JSON object that conforms to the Location Protocol's data model.
- **Reference**: See the [Base Data Model](../specification/data-model.md) and [Composable Fields](../specification/composable-fields.md) documentation for field definitions.

**2. Schema Validation**
Before proceeding, validate your payload against the official Location Protocol JSON Schema. This step ensures structural and data type correctness, preventing downstream errors.

- **Action**: Use a standard JSON Schema validator (e.g., AJV) to check the payload against the published schema.
- **Error Handling**: If validation fails, review the error messages to correct missing fields, data type mismatches, or incorrect enum values.

**3. Map Fields to the EAS Schema**
Map each payload field to the schema field of the same name, as described in [Schema Registration](../appendices/eas-integration.md#schema-registration) and [Attestation Creation](../appendices/eas-integration.md#attestation-creation):

- Serialize a non-string `location`, and `extensions`, as valid JSON, preferably compact RFC 8785.
- Give each optional field that the schema includes and the payload omits its zero value (`0` or `""`).
- Pass the values to the EAS SDK's `SchemaEncoder` in the order of the registered schema string. It ABI-encodes them into the attestation's `data`.

**4. Signing and Submission**
How the record is signed depends on how it is carried.

- **EAS, off-chain**: Sign the attestation as EIP-712 typed data, for example with the EAS SDK's `signOffchainAttestation`. The signature covers the attestation message, which includes the ABI-encoded `data` (see [What an Attestation Covers](../appendices/eas-integration.md#what-an-attestation-covers)). See [Creating an Off-chain Attestation](../appendices/eas-integration.md#creating-an-off-chain-attestation).
- **EAS, on-chain**: Call `attest` on the EAS contract. The contract records the caller as the attester, so the request carries no separate signature; for delegated and proxy attestations, see [What an Attestation Covers](../appendices/eas-integration.md#what-an-attestation-covers). The transaction is final only once it is mined, which can take time depending on network conditions. Ensure your application is configured for the correct network (e.g., Sepolia for testing, Ethereum Mainnet for production) and has funds to cover gas fees.
- **Off-Chain Storage**: For large data such as media, store it on a decentralized storage network like IPFS and include the resulting Content Identifier (CID) in the payload. This minimizes on-chain data costs.

**5. Verification**
Verification confirms the authenticity and integrity of a signed Location Record. It can be done locally for immediate checks, or by querying the blockchain.

- **Local verification of an off-chain EAS attestation**: Make the checks in [Verifying an Off-chain Attestation](../appendices/eas-integration.md#verifying-an-off-chain-attestation): envelope, domain, UID, signature against an attester address the verifier trusts, and that `data` decodes, with the schema string whose UID matches the attestation's `schema`, to a valid Location Payload. This needs no network call.
- **On-chain verification**:

    1. Query the attestation service (e.g., EAS contract) using the attestation's unique ID (UID).
    2. Confirm that the attestation exists on-chain, is not revoked, and was made by the expected attester address.

### Troubleshooting Guide

Refer to this guide for common failure modes and their resolutions.

| Failure Mode                       | Common Cause(s)                                                                                                                 | Resolution Steps                                                                                                                                                                                                                                                                     |
| :--------------------------------- | :------------------------------------------------------------------------------------------------------------------------------ | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Schema Validation Failure**      | Missing required fields, incorrect data types, or invalid enum values.                                                          | 1. Compare the payload structure against the official [JSON Schema](../specification/schemas.md). <br> 2. Ensure all required fields (`lp_version`, `srs`, `location_type`, `location`) are present. <br> 3. Verify that data types (e.g., string, number) match the schema definition. |
| **Encoding Mismatch**              | Values passed to `SchemaEncoder` out of schema order, or with names or types that differ from the schema string. A `location` or `extensions` value that is not valid JSON. | 1. Pass the values in the order of the registered schema string, with its names and types. <br> 2. Serialize a non-string `location`, and `extensions`, as valid JSON, preferably with an RFC 8785 library.                                                                               |
| **Signature Verification Failure** | The data signed does not exactly match the data being verified. The wrong private key was used.                                 | 1. Check what the signature covers ([What an Attestation Covers](../appendices/eas-integration.md#what-an-attestation-covers)): the EIP-712 attestation message, including the ABI-encoded `data`. <br> 2. Ensure the exact same schema and field values are used for both signing and verification. <br> 3. Verify the signer's address corresponds to the private key used to create the signature. |
| **EAS Transaction Reverted**       | Insufficient gas, incorrect schema UID, invalid recipient address, or attesting to a non-existent schema on the target network. | 1. Increase the gas limit for the transaction. <br> 2. Verify the Schema UID is correct for the network you are using (e.g., Sepolia vs. Mainnet). <br> 3. Ensure the schema is registered in the EAS Schema Registry on the correct network before attesting.                      |
| **Off-Chain Data Not Found**       | The CID in the attestation points to data that is no longer available or was never pinned on IPFS.                              | 1. Ensure that off-chain data is successfully uploaded and pinned to a reliable IPFS pinning service. <br> 2. Verify the CID is correct and accessible via a public IPFS gateway.                                                                                                    |

### Implementation Checklist

Use this checklist to ensure your integration is complete and ready for production.

- [ ] **Data Preparation**: Payloads are correctly structured with all required base fields.
- [ ] **Schema Validation**: A validation step is included to check all payloads against the official JSON Schema before processing.
- [ ] **Schema Encoding**: Values are passed to the EAS schema in the order of its schema string, omitted optional fields take their zero value, and a non-string `location`, and `extensions`, is valid JSON, preferably compact RFC 8785.
- [ ] **Signing**: Records are signed with the correct private key: as EIP-712 typed data off-chain, or by the attester's transaction on-chain.
- [ ] **Attestation Service**: The integration correctly targets EAS, on-chain or off-chain, on the appropriate network.
- [ ] **Error Handling**: The application gracefully handles potential errors like schema violations, signature failures, and network transaction reversions.
- [ ] **Verification Logic**: Both local (synchronous) and on-chain (asynchronous) verification mechanisms are implemented as needed.
- [ ] **Off-Chain Storage**: If used, the IPFS integration includes robust pinning and CID management.
- [ ] **Network Configuration**: The application can be easily configured for different networks (e.g., testnets, mainnet).
- [ ] **Security**: Private keys are managed securely, and all inputs are sanitized.

---

[:material-arrow-left: Back to Implementation Overview](index.md){ .md-button .md-button--primary }
