## Core Concepts

This document establishes the fundamental concepts, terminology, and architecture of the Location Protocol. It provides the essential vocabulary and conceptual framework for understanding and implementing the protocol, serving as a foundation for the entire specification.

### Core Terminology

The following terms are used consistently throughout the specification. Precise definitions are critical for correct implementation.

**Location Protocol**: A standardized framework and set of rules for creating, sharing, and verifying location information in a decentralized and cryptographically secure manner. It is a specification, not a single piece of software, designed to be implementation-agnostic.

**Location Payload**: The core data structure containing the location information itself, along with essential metadata. It includes required base fields that ensure the data is unambiguous and parsable.

The primary fields include:

- `lp_version`: The version of the Location Protocol specification the payload adheres to (e.g., `"0.3.0"`).
- `srs`: The Spatial Reference System URI (e.g., `http://www.opengis.net/def/crs/OGC/1.3/CRS84`) that defines the coordinate system.
- `location_type`: An identifier for the format of the `location` data (e.g., `coordinate-decimal+lon-lat`, `geojson-point`).
- `location`: The geospatial data itself, formatted according to `location_type`.

```json
{
  "lp_version": "0.3.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "coordinate-decimal+lon-lat",
  "location": [-103.771556, 44.967243]
}
```

**Location Record**: A structured, portable representation of location data that can optionally be cryptographically signed for verification. When signed, a Location Record becomes a verifiable claim (often called a "Location Attestation") that provides evidence an event occurred at a specific place and time. The protocol is designed to support both signed and unsigned records, enabling use across centralized, decentralized, and hybrid systems.

**Location Stamp**: One unit of evidence about a location, produced by a single proof mechanism such as a device's signed sensor reading or a proof bundle. A claim states an *asserted* location, where the signer says the event took place. A stamp reports an *observed* location, where the evidence indicates it took place. A stamp is evidence for or against a claim and is not itself a claim. It is carried in the payload's optional `stamp_type` and `stamp` fields (see [Proof Extension Framework](../specification/composable-fields.md#proof-extension-framework)).

**Digital Keys**: A pair of mathematically linked values that identifies a signer. The signer keeps the *private key* secret and uses it to sign. The *public key*, or an address derived from it, is shared so that others can check the signer's signatures. One key pair is typically used for many records.

**Digital Signature**: A value produced using a private key that binds the signer to specific data, according to a signature scheme. A verifier can use the corresponding public key, or in some schemes an address derived from it, to check that the signed data has not changed and that the signature was made using the corresponding private key. A signature is different from a key: a key can be used to sign many messages, while a signature is tied to the data and context it was created for. A valid signature does not by itself establish the signer's real-world identity or the truth of the signed claim. See [What a Signature Covers](../implementation/encoding.md#what-a-signature-covers) for what is signed when a Location Record is signed, and how each kind of signature is checked.

**Schema**: Defines the structure, data types, and validation rules for a Location Payload. Schemas are essential for ensuring data consistency and integrity across different implementations. Systems like the Ethereum Attestation Service (EAS) use schemas to register and validate the structure of records before they are stored.

**Proof Types**: Refers to the different methods and evidence used to generate and support a Location Record. The protocol is extensible to support a variety of proof mechanisms, which can be specified in the payload's optional proof fields (`stamp_type` and `stamp`). These can range from simple assertions to complex, multi-source verifications.

Examples of conceptual proof categories include:

- **Sensor Data**: Evidence from device sensors like GPS, Wi-Fi, or magnetometers.
- **Network**: Triangulation and signed confirmations from distributed network nodes.
- **Social**: Confirmations or challenges from peers attesting to a location.
- **Authority-based**: Verification from a trusted entity, such as an event organizer or government official.

### System Architecture and Data Flow

The protocol's architecture separates the data payload from the attestation, enabling a flexible and modular system.

#### **Conceptual Architecture**

The core components interact to create a verifiable location record. The `Location Payload` is the data, the `Schema` is its blueprint, and the `Location Record` can optionally be cryptographically signed for verification.

```mermaid
graph TD;
    A["Location Payload <br/> (lp_version, srs, location_type, location)"] -->|is structured by| B(Schema);
    A -->|is contained within| C(Location Record);
    D(Signer) -->|optionally signs| C;
```

#### **Data Record Flow**

Creating a valid Location Record follows a clear, sequential process, ensuring that data is well-formed and optionally signed before being shared or verified.

```mermaid
graph TD;
    A(Data Preparation <br/> Collect location data) --> B(Schema Validation <br/> Validate against schema);
    B --> C(Payload Encoding <br/> Serialize to canonical format);
    C --> D{Sign Record?};
    D -- Yes --> E(Record Signing <br/> Sign with private key);
    D -- No --> F(Store/Share Unsigned);
    E --> G(Verification <br/> Verify signature and data integrity);
```

### Protocol vs. Implementation

It is crucial to distinguish between the protocol specification and its various implementations.

- The **Location Protocol** is the set of rules and data formats described in this specification. It defines _what_ a valid Location Payload and Record are.
- An **implementation** is a specific software system that uses the protocol. For example, the Ethereum Attestation Service (EAS) can serve as an on-chain backend for creating, storing, and resolving signed Location Records, while ATProto provides another implementation pattern for the decentralized social web. The protocol is designed to be implementation-agnostic.

### Spatial Reference Systems (SRS)

A Spatial Reference System (SRS), also known as a Coordinate Reference System (CRS), is a framework used to precisely define locations on Earth's surface (or other celestial bodies). Every Location Payload must include an `srs` identifier. The protocol follows OGC standards and accepts either canonical form — the HTTP URI (e.g. `http://www.opengis.net/def/crs/OGC/1.3/CRS84` for WGS 84 with longitude/latitude order) or the equivalent URN (e.g. `urn:ogc:def:crs:OGC:1.3:CRS84`). This field is mandatory so that consumers know how the coordinate values are derived: the datum, the units and whether they are projected. Coordinate order is fixed by the `location_type`, never by the `srs` (see [Axis Order](../specification/location-types.md#axis-order)). See [CRS Identifiers: URIs and URNs](../appendices/srs.md#crs-identifiers-uris-and-urns) for the full pattern definitions.

### Extensibility Framework

The Location Protocol is designed for extensibility to support evolving use cases and technologies. The framework allows for the registration and use of new identifiers for core components, enabling community-driven expansion without altering the base specification.

Key extension points include:

- **Location Types**: New `location_type` identifiers can be proposed to support different geospatial data formats beyond the core set.
- **Proof Types**: The `stamp_type` and `stamp` fields allow new proof mechanisms to be defined, enabling different strategies for location verification.
- **Composable Fields**: Optional fields can be added to payloads to support use cases like attaching media, structured attributes, timestamps, or other contextual data.

---

[:material-arrow-left: Back to Introduction Overview](index.md){ .md-button .md-button--primary }
