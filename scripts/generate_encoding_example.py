"""Regenerate the encoded payload used in docs/spec-page/implementation/examples.md.

Encodes the example payload as canonical CBOR, then as unpadded Base64url.
"""

import base64

import cbor2


def generate_examples_payload():
    payload = {
        "lp_version": "1.0.0",
        "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
        "location_type": "coordinate-decimal+lon-lat",
        "location": [-74.006, 40.7128],
    }

    # canonical=True gives deterministic key ordering
    cbor_data = cbor2.dumps(payload, canonical=True)
    encoded = base64.urlsafe_b64encode(cbor_data).rstrip(b"=").decode("utf-8")

    print("Payload Data:", payload)
    print("Base64url Encoded:", encoded)


if __name__ == "__main__":
    generate_examples_payload()
