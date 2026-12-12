# EIP-712 verification

A small Dart script that verifies an [EIP-712](https://eips.ethereum.org/EIPS/eip-712) signed object, such as an EAS off-chain attestation. It checks the rules in the spec's [Off-chain Attestations](../../docs/spec-page/appendices/eas-integration.md#off-chain-attestations) section against real files.

## What it does

- **Default:** rebuilds the EIP-712 digest from `domain`, `types`, `primaryType` and `message`, and recovers the address that signed it. It uses no EAS-specific logic, and reads the typed data from the top level or from under `sig`.
- **`--eas`:** adds the checks the EAS SDK makes on an off-chain attestation: envelope version, domain, `types`, the recomputed `uid`, and the attester.

It does not check revocation, which needs an RPC call, and it only reports expiry.

## Usage

Requires the [Dart SDK](https://dart.dev/get-dart) 3.11 or later.

```bash
dart pub get
dart run bin/eip712_verify.dart example.json --eas
```

| Option | Purpose |
| --- | --- |
| `--eas` | Run the EAS off-chain attestation checks. |
| `--expect 0xADDRESS` | The attester the signature must recover to. |
| `--chain-id N` | The chain the attestation must be for. |
| `--eas-contract 0xADDRESS` | The EAS contract, for chains the script does not know. |

Without `--expect`, the script compares against the file's own `signer` field. That confirms the file is consistent, not who signed it, so pass `--expect` with an address you trust.

The exit code is `0` if the object is valid, `1` if it is not, and `2` if the file is malformed.

`example.json` is the version 1 attestation shown in the spec.
